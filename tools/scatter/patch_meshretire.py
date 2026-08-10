"""Hold an external mesh's geometry for a few frames after its handle is destroyed.

AssetReplacer::destroyExternalMesh erased the map entry, which owns the geometry outright, so the vertex and
index buffers were freed the moment the client destroyed the handle. The GPU can still be reading them: ray
tracing hit shaders fetch attributes from a geometry's index buffer, and RtxOptions::enablePreviousTLAS means
the previous frame's TLAS may still hold an instance whose BLAS was built from that geometry.

Two dumps on 2026-08-10 faulted in exactly that memory -- 0x1F60DDC000 sat 32% inside a terrain chunk's
modified index buffer with Primary Rays finished and Reflection PSR pending, and 0x1EAA1A8000 sat just past
another one with Volume Integrate Raytracing finished and Primary Rays pending. Both were DMA page faults with
an engine reset, and both happened while teleporting, which unloads many cells at once and so destroys many
meshes in a single frame.

Applied by script because these files use CRLF and exact-match edits fail against LF anchors. All-or-nothing:
if any anchor is missing or ambiguous nothing is written, so a partial edit cannot leave the tree broken.
"""

from pathlib import Path

ROOT = Path(r"c:\rtxgames\Vibe-Reverse-Engineering\remixplusclean_numos3\dxvk-remix\src\dxvk\rtx_render")

EDITS = [
    (ROOT / "rtx_asset_replacer.h", "declare", """    void destroyExternalMesh(remixapi_MeshHandle handle);
""", """    /// Retires an external mesh. The handle stops resolving immediately, but the geometry it owns is held
    /// for a few frames before release -- see the definition for why releasing it at once faults the GPU.
    void destroyExternalMesh(remixapi_MeshHandle handle, uint32_t currentFrameId);

    /// Releases geometry retired long enough ago that no submitted work can still reference it. Once a frame.
    void releaseRetiredExternalMeshes(uint32_t currentFrameId);
"""),

    (ROOT / "rtx_asset_replacer.h", "member",
     """    std::unordered_map<remixapi_MeshHandle, std::unique_ptr<std::vector<RasterGeometry>>> m_extMeshes {};
""",
     """    std::unordered_map<remixapi_MeshHandle, std::unique_ptr<std::vector<RasterGeometry>>> m_extMeshes {};
    /// Geometry whose handle has been destroyed, paired with the frame it was retired on, waiting out the
    /// in-flight window before it is released.
    std::vector<std::pair<uint32_t, std::unique_ptr<std::vector<RasterGeometry>>>> m_retiredExtMeshes {};
"""),

    (ROOT / "rtx_asset_replacer.cpp", "implement",
     """void AssetReplacer::destroyExternalMesh(remixapi_MeshHandle handle) {
  m_extMeshes.erase(handle);
}
""",
     """void AssetReplacer::destroyExternalMesh(remixapi_MeshHandle handle, uint32_t currentFrameId) {
  auto found = m_extMeshes.find(handle);
  if (found == m_extMeshes.end()) {
    return;
  }

  // The handle stops resolving now, but the geometry it owns is not released yet.
  //
  // Erasing outright frees the vertex and index buffers on the spot, and the GPU may still be reading them:
  // ray tracing hit shaders fetch attributes from a geometry's index buffer, and enablePreviousTLAS means the
  // previous frame's TLAS can still hold an instance whose BLAS was built from this geometry. Two crash dumps
  // faulted in precisely that memory, one 32% inside a terrain chunk's modified index buffer during Primary
  // Rays and one just past another during Volume Integrate Raytracing. Both happened while teleporting, which
  // destroys a great many meshes in one frame and so hits the window far more often than normal play.
  m_retiredExtMeshes.emplace_back(currentFrameId, std::move(found->second));
  m_extMeshes.erase(found);
}

void AssetReplacer::releaseRetiredExternalMeshes(uint32_t currentFrameId) {
  // Held for the geometry-data window plus the frames that may still be in flight.
  //
  // The window alone is not enough. It governs when a BLAS may be freed, and this geometry has to outlive the
  // BLAS built from it, not merely match it; and the destroy runs on the CS thread, where earlier submissions
  // can still be executing. The margin covers that.
  constexpr uint32_t kInFlightMargin = 3;
  const uint32_t hold = RtxOptions::numFramesToKeepGeometryData() + kInFlightMargin;
  if (currentFrameId <= hold) {
    return;
  }

  const uint32_t oldest = currentFrameId - hold;
  for (auto iter = m_retiredExtMeshes.begin(); iter != m_retiredExtMeshes.end(); ) {
    if (iter->first < oldest) {
      iter = m_retiredExtMeshes.erase(iter);
    } else {
      ++iter;
    }
  }
}
"""),

    (ROOT / "rtx_scene_manager.cpp", "call-site",
     """      m_pReplacer->destroyExternalMesh(handle);
""",
     """      m_pReplacer->destroyExternalMesh(handle, m_device->getCurrentFrameId());
"""),

    (ROOT / "rtx_scene_manager.cpp", "per-frame",
     """    manageTextureVram();
""",
     """    manageTextureVram();

    // Release geometry belonging to meshes destroyed a few frames ago, now that nothing still in flight can
    // reference it. Deferred rather than freed on destroy because ray tracing reads a geometry's index buffer
    // and the previous frame's TLAS may still reach it.
    m_pReplacer->releaseRetiredExternalMeshes(m_device->getCurrentFrameId());
"""),
]


def main():
    loaded = {}
    for path, _, _, _ in EDITS:
        if path not in loaded:
            raw = path.read_bytes()
            loaded[path] = {
                "newline": "\r\n" if b"\r\n" in raw else "\n",
                "text": raw.decode("utf-8").replace("\r\n", "\n"),
            }

    problems = []
    for path, name, old, _ in EDITS:
        count = loaded[path]["text"].count(old)
        if count != 1:
            problems.append(f"{path.name} / {name}: found {count} times, expected 1")
    if problems:
        print("refusing to write:")
        for p in problems:
            print(f"  {p}")
        return 1

    for path, name, old, new in EDITS:
        loaded[path]["text"] = loaded[path]["text"].replace(old, new, 1)
        print(f"  applied {path.name} / {name}")

    for path, state in loaded.items():
        path.write_bytes(state["text"].replace("\n", state["newline"]).encode("utf-8"))
        print(f"wrote {path.name} ({len(state['text']):,} chars)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
