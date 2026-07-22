"""Wave 3 benchmark and fault foundry stubs."""

from vulcan_continuum.foundry.benchmark_task import (
    BNM001_REQUIREMENT_ID,
    BenchmarkTask,
    BenchmarkTaskError,
    REQUIRED_BENCHMARK_TASK_FIELDS,
    require_benchmark_task_metadata,
)
from vulcan_continuum.foundry.ontology import (
    FAILURE_ONTOLOGY_DIMENSIONS,
    FailureDimension,
    FailureOntology,
)
from vulcan_continuum.foundry.population import (
    EVALUATION_POPULATION_CLASSES,
    PopulationClass,
)
from vulcan_continuum.foundry.prevalence import (
    DEFAULT_PREVALENCE_PATH,
    FoundryPrevalence,
    PrevalenceError,
    load_foundry_prevalence,
    prevalence_matches_vignettes,
)
from vulcan_continuum.foundry.vignettes import (
    DEFAULT_FOUNDRY_VIGNETTE_DIR,
    FOUNDRY_PREVALENCE_FILENAME,
    FOUNDRY_VIGNETTE_SCHEMA,
    FoundryVignette,
    FoundryVignetteError,
    REQUIRED_FOUNDRY_VIGNETTE_FIELDS,
    load_foundry_vignette,
    load_foundry_vignettes,
)

__all__ = [
    "BNM001_REQUIREMENT_ID",
    "BenchmarkTask",
    "BenchmarkTaskError",
    "DEFAULT_FOUNDRY_VIGNETTE_DIR",
    "DEFAULT_PREVALENCE_PATH",
    "EVALUATION_POPULATION_CLASSES",
    "FAILURE_ONTOLOGY_DIMENSIONS",
    "FOUNDRY_PREVALENCE_FILENAME",
    "FOUNDRY_VIGNETTE_SCHEMA",
    "FailureDimension",
    "FailureOntology",
    "FoundryPrevalence",
    "FoundryVignette",
    "FoundryVignetteError",
    "PopulationClass",
    "PrevalenceError",
    "REQUIRED_BENCHMARK_TASK_FIELDS",
    "REQUIRED_FOUNDRY_VIGNETTE_FIELDS",
    "require_benchmark_task_metadata",
    "load_foundry_prevalence",
    "load_foundry_vignette",
    "load_foundry_vignettes",
    "prevalence_matches_vignettes",
]
