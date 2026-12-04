using System;
using System.IO;

// Converts a full-moon DDS from the player's Morrowind archive to NUMOS's NMON format.
public static class OpenMWMoonMap
{
    const int DataOffset = 128;
    const double AlbedoRange = 3.5;

    public static void Write(string ddsPath, string outputPath)
    {
        byte[] dds = File.ReadAllBytes(ddsPath);
        if (dds.Length < DataOffset || BitConverter.ToUInt32(dds, 0) != 0x20534444 ||
            BitConverter.ToUInt32(dds, 4) != 124 || BitConverter.ToUInt32(dds, 84) != 0x33545844)
            throw new InvalidDataException("Expected a Morrowind DXT3 moon texture: " + ddsPath);
        int height = BitConverter.ToInt32(dds, 12);
        int width = BitConverter.ToInt32(dds, 16);
        if (width < 4 || height < 4 || width > 1024 || height > 1024 ||
            width % 4 != 0 || height % 4 != 0 || dds.Length < DataOffset + width * height)
            throw new InvalidDataException("Invalid moon texture dimensions: " + ddsPath);

        byte[] rgba = DecodeDxt3(dds, width, height);
        int left = width, top = height, right = -1, bottom = -1;
        for (int y = 0; y < height; y++)
        {
            for (int x = 0; x < width; x++)
            {
                if (rgba[(y * width + x) * 4 + 3] == 0)
                    continue;
                left = Math.Min(left, x);
                right = Math.Max(right, x);
                top = Math.Min(top, y);
                bottom = Math.Max(bottom, y);
            }
        }
        int mapHeight = Math.Min(right - left + 1, bottom - top + 1);
        if (mapHeight < 4)
            throw new InvalidDataException("The moon texture has no opaque disc: " + ddsPath);

        int mapWidth = mapHeight * 2;
        double centerX = (left + right) * 0.5;
        double centerY = (top + bottom) * 0.5;
        double radius = (mapHeight - 1) * 0.5;
        double[] colors = new double[mapWidth * mapHeight * 3];
        double[] linear = new double[256];
        for (int i = 0; i < linear.Length; i++)
        {
            double s = i / 255.0;
            linear[i] = s <= 0.04045 ? s / 12.92 : Math.Pow((s + 0.055) / 1.055, 2.4);
        }

        // The supplied texture shows a disc. Project the same view over both hemispheres
        // so the near side faces the observer and the longitude seam is continuous.
        double luminance = 0, area = 0;
        double[] longitude = new double[mapWidth];
        for (int x = 0; x < mapWidth; x++)
            longitude[x] = Math.Sin(((x + 0.5) / mapWidth - 0.5) * 2 * Math.PI);
        for (int y = 0; y < mapHeight; y++)
        {
            double latitude = (0.5 - (y + 0.5) / mapHeight) * Math.PI;
            double weight = Math.Cos(latitude);
            double sy = centerY - radius * Math.Sin(latitude);
            int y0 = (int)sy;
            int y1 = Math.Min(y0 + 1, height - 1);
            double fy = sy - y0;
            for (int x = 0; x < mapWidth; x++)
            {
                double sx = centerX + radius * longitude[x] * weight;
                int x0 = (int)sx;
                int x1 = Math.Min(x0 + 1, width - 1);
                double fx = sx - x0;
                int offset = (y * mapWidth + x) * 3;
                for (int c = 0; c < 3; c++)
                {
                    double topValue = linear[rgba[(y0 * width + x0) * 4 + c]] * (1 - fx)
                        + linear[rgba[(y0 * width + x1) * 4 + c]] * fx;
                    double bottomValue = linear[rgba[(y1 * width + x0) * 4 + c]] * (1 - fx)
                        + linear[rgba[(y1 * width + x1) * 4 + c]] * fx;
                    colors[offset + c] = topValue * (1 - fy) + bottomValue * fy;
                }
                luminance += weight * (0.2126 * colors[offset] + 0.7152 * colors[offset + 1]
                    + 0.0722 * colors[offset + 2]);
                area += weight;
            }
        }
        double encode = 255 / (AlbedoRange * Math.Max(luminance / area, 1e-6));
        using (BinaryWriter writer = new BinaryWriter(File.Create(outputPath)))
        {
            writer.Write(0x4e4f4d4e); // NMON, little endian
            writer.Write(1);
            writer.Write(mapWidth);
            writer.Write(mapHeight);
            for (int pixel = 0; pixel < colors.Length; pixel += 3)
            {
                for (int c = 0; c < 3; c++)
                    writer.Write((byte)Math.Min(colors[pixel + c] * encode + 0.5, 255));
                writer.Write((byte)128); // No displacement height.
            }
        }
    }

    static byte[] DecodeDxt3(byte[] dds, int width, int height)
    {
        byte[] rgba = new byte[width * height * 4];
        int[] palette = new int[12];
        int block = DataOffset;
        for (int y = 0; y < height; y += 4)
        {
            for (int x = 0; x < width; x += 4, block += 16)
            {
                Decode565(BitConverter.ToUInt16(dds, block + 8), palette, 0);
                Decode565(BitConverter.ToUInt16(dds, block + 10), palette, 3);
                for (int c = 0; c < 3; c++)
                {
                    palette[6 + c] = (2 * palette[c] + palette[3 + c]) / 3;
                    palette[9 + c] = (palette[c] + 2 * palette[3 + c]) / 3;
                }
                uint indices = BitConverter.ToUInt32(dds, block + 12);
                for (int i = 0; i < 16; i++)
                {
                    int pixel = ((y + i / 4) * width + x + i % 4) * 4;
                    int color = (int)((indices >> (2 * i)) & 3) * 3;
                    rgba[pixel] = (byte)palette[color];
                    rgba[pixel + 1] = (byte)palette[color + 1];
                    rgba[pixel + 2] = (byte)palette[color + 2];
                    rgba[pixel + 3] = (byte)(17 * ((dds[block + i / 2] >> (4 * (i % 2))) & 15));
                }
            }
        }
        return rgba;
    }

    static void Decode565(int color, int[] palette, int start)
    {
        int red = (color >> 11) & 31;
        int green = (color >> 5) & 63;
        int blue = color & 31;
        palette[start] = (red << 3) | (red >> 2);
        palette[start + 1] = (green << 2) | (green >> 4);
        palette[start + 2] = (blue << 3) | (blue >> 2);
    }
}
