"""LiveCraft: Minecraft 1.21.1 (Fabric) as a pixels + keyboard/mouse environment."""
__all__ = ["MinecraftEnv", "EnvironmentError", "ActionInterrupted"]


def __getattr__(name):
    if name in __all__:
        from . import gym_env
        return getattr(gym_env, name)
    raise AttributeError(name)
