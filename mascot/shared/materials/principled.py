# Blender 4.x renamed several Principled sockets from 3.x. Skipping a missing
# socket keeps the generator working across point releases without hiding a
# failed whole-material setup.
def set_principled(bsdf, values):
    for socket_name, value in values.items():
        socket = bsdf.inputs.get(socket_name)
        if socket is not None:
            socket.default_value = value


# Resolve the node by type instead of its display name because "Principled
# BSDF" is localized when Blender runs in another UI language. Raising here is
# intentional: a new material with no Principled node means the startup file
# or Blender defaults changed, and silently skipping would produce grey parts.
def find_principled(nodes):
    for node in nodes:
        if node.type == "BSDF_PRINCIPLED":
            return node
    raise RuntimeError("Default Principled BSDF node was not found")
