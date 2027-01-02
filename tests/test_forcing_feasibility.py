"""Include the isolated research guardrail tests in ordinary CI discovery."""
from research.forcing_feasibility.test_feasibility import FeasibilityTests

__all__ = ["FeasibilityTests"]
