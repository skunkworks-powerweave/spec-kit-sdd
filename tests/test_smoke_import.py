"""Smoke test: the package and every public symbol import cleanly."""


def test_package_imports():
    import spec_kit_sdd  # noqa: F401

    assert spec_kit_sdd.__version__ == "1.0.0"


def test_public_symbols_present():
    import spec_kit_sdd as sk

    for name in (
        "SpecKitSuite",
        "SpecKitSuiteService",
        "SuiteDependencies",
        "DEFAULT_CONSTITUTION_PRINCIPLES",
        "VALID_OPERATIONS",
        "VALID_ARTIFACT_KINDS",
        "FORBIDDEN_OUTPUT_KINDS",
        "GenerateSpecResult",
        "GeneratePlanResult",
        "GenerateTasksResult",
        "AnalyzeSpecChainResult",
        "ConstitutionCheckGateViolation",
        "IndependentTestGateViolation",
        "MigrationReversibilityGateViolation",
        "InvalidSuiteInput",
        "SpecKitInvocationsPersistence",
    ):
        assert hasattr(sk, name), f"missing public symbol: {name}"
        assert name in sk.__all__, f"{name} not exported in __all__"


def test_suite_is_runtime_checkable_protocol():
    from spec_kit_sdd import SpecKitSuite, SpecKitSuiteService

    suite = SpecKitSuite()
    # SpecKitSuiteService is a runtime_checkable Protocol; the concrete suite
    # satisfies it.
    assert isinstance(suite, SpecKitSuiteService)
