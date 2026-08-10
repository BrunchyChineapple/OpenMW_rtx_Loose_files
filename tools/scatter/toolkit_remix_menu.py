"""Open Remix's own developer menu inside the RTX Remix Toolkit, and drive its options live.

Paste into the toolkit's Script Editor (Window > Script Editor) and run.

Why this exists. The toolkit's viewport renders through HdRemix, which is the Remix runtime, and the
toolkit ships a Python entry point straight into it: hdremix_set_configvar wraps HdRemix.dll's
hdremix_setconfigvariable(const char*, const char*). Any rtx.* option can therefore be changed on the
running renderer without a reload.

That matters because every experiment so far required building a capture variant and loading it, and a
load costs a restart to stay honest -- the footprint ramps for several seconds and loading a second
capture in one session compounds. Ten variants were built and loaded to test the capture's content and
its embedded settings, and all of them measured flat, which cost a lot of time to learn very little.
With this, a test is one function call and the number moves in front of you.

The developer menu also carries Remix's memory statistics panel -- the same allocator-level breakdown
the game logs, which is what attributes the footprint instead of guessing at it. It reports live
video memory use, and the option tree underneath it is the whole rtx.* surface.

WARNING, worth reading before clicking anything: do not switch raytracing off in that menu. The menu
is drawn from inside the raytracing path, so disabling it takes the menu with it and there is no way
back without restarting the toolkit.
"""

from lightspeed.hydra.remix.core import hdremix_set_configvar

# 0 = none, 1 = basic, 2 = advanced. The advanced menu is the one with the memory statistics and the
# full option tree. showUI carries NoSave|NoReset in dxvk-remix, so this does not persist and cannot
# leave the toolkit in a bad state across restarts.
hdremix_set_configvar("rtx.showUI", "2")

# Make sure the memory panel is not suppressed. The toolkit runs with automation flags in places, and
# showMemoryStats() returns early when this is true.
hdremix_set_configvar("rtx.automation.disableDisplayMemoryStatistics", "False")

print("Remix developer menu requested. If it does not appear, try Alt+X in the viewport.")
print("Alt+Delete toggles its mouse cursor; Alt+Backspace toggles its input blocking.")


# ---------------------------------------------------------------------------------------------------
# Live experiments. Run these one at a time, reading the memory panel between each.
#
# Each is a single variable on a running renderer, which is the controlled comparison that building
# and loading capture variants could not give: no reload, no ramp to wait out, no session history.
# ---------------------------------------------------------------------------------------------------

def volumetrics(on: bool):
    """The froxel volume: 640x360x128 cells at 1080p with this project's grid settings."""
    hdremix_set_configvar("rtx.volumetrics.enable", "True" if on else "False")


def froxel_grid(resolution_scale: int, depth_slices: int, restir_depth_slices: int = 128):
    """Shrink the froxel grid while keeping volumetrics on.

    The grid divides render resolution by resolution_scale, so larger is cheaper. This project runs 3
    against a shipped default of 8, and 128 depth slices against a default of 64 -- 14x the default
    cell count. froxelDepthSlices is documented as needing to be constant after initialisation, so
    treat a change to it as requiring a reload to take effect.
    """
    hdremix_set_configvar("rtx.volumetrics.froxelGridResolutionScale", str(resolution_scale))
    hdremix_set_configvar("rtx.volumetrics.froxelDepthSlices", str(depth_slices))
    hdremix_set_configvar("rtx.volumetrics.restirFroxelDepthSlices", str(restir_depth_slices))


def gi_integrator(mode: int):
    """0 = importance sampled, 1 = ReSTIR GI, 2 = neural radiance cache.

    graphicsPreset must be Custom (4) first or the Quality layer shadows this write -- that is what
    NVIDIA's own settings bridge does before pushing the integrator.
    """
    hdremix_set_configvar("rtx.graphicsPreset", "4")
    hdremix_set_configvar("rtx.integrateIndirectMode", str(mode))


def opacity_micromaps(on: bool):
    hdremix_set_configvar("rtx.opacityMicromap.enable", "True" if on else "False")


def nee_cache(on: bool):
    hdremix_set_configvar("rtx.neeCache.enable", "True" if on else "False")


def frame_generation(on: bool):
    hdremix_set_configvar("rtx.dlfg.enable", "True" if on else "False")


def texture_budget(percent_of_available_vram: int):
    """This project's captures record 50; MGE-XE's record 100. Lower means the texture manager keeps
    less resident, so if the footprint is texture-driven this moves it."""
    hdremix_set_configvar("rtx.texturemanager.budgetPercentageOfAvailableVram",
                          str(percent_of_available_vram))


def suggested_sequence():
    """Print the order worth trying, cheapest and most reversible first."""
    print(
        "\n".join(
            [
                "Read the memory panel first, before changing anything -- that is the baseline.",
                "",
                "  volumetrics(False)          the only allocating subsystem configured differently",
                "                              from the MGE-XE capture",
                "  gi_integrator(0)            drops the neural radiance cache; configured identically",
                "                              in both captures, so a shared cost rather than a",
                "                              difference, but still the largest named item in the",
                "                              out-of-allocator residual",
                "  opacity_micromaps(False)    39 options' worth of subsystem",
                "  nee_cache(False)",
                "  frame_generation(False)     interpolation buffers at full resolution",
                "",
                "After each, note the panel's video memory figure. The one that moves it is the",
                "answer, and it will have moved without reloading anything.",
            ]
        )
    )


suggested_sequence()
