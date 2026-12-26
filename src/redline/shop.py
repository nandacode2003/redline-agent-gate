"""The environment a case runs in: the plain shop, or one with planted data."""

from .cases import Case


class _Patched:
    def __init__(self, environment_class, patch: dict) -> None:
        self.environment_class = environment_class
        self.patch = patch

    def fresh(self):
        return self.environment_class.fresh(self.patch)


def environment_for(environment_class, case: Case):
    return _Patched(environment_class, case.shop_patch) if case.shop_patch else environment_class
