# Object and datablock names live here because other capabilities depend on
# them: materials prefix their datablocks for cleanup, the generator looks up
# its collection for rerun replacement, and the root empty is the single
# transform parent of the whole icon rig. The "Mascot_" prefix lets cleanup
# remove only data this generator owns.
COLLECTION_NAME = "Mascot"
DATA_PREFIX = "Mascot_"
ROOT_NAME = "PetRoot"
ROOT_DISPLAY_SIZE = 0.65
