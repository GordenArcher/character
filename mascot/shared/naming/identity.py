# Object and datablock names live here because other capabilities depend on
# them: materials prefix datablocks for cleanup, the generator replaces its
# own collection on rerun, and MaeFemi is the single transform parent of the
# whole portrait rig. The "Mascot_" prefix lets cleanup remove only data this
# generator owns.
COLLECTION_NAME = "Mascot"
DATA_PREFIX = "Mascot_"
ROOT_NAME = "MaeFemi"
ROOT_DISPLAY_SIZE = 0.12
