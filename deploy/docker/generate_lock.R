# Preflight step (R Shiny only): generate a renv.lock for a project that
# doesn't ship one, before the real `docker build` runs. build_and_run.sh
# invokes this via `docker run` against the `deps-base` build stage — the
# same compile environment (apt headers, BASE_IMAGE) the real build will
# use — so a CRAN-latest package that fails to compile against this image's
# system libraries (e.g. terra needing a newer GDAL than the image ships)
# surfaces here, before the real build, instead of buried in `docker build`
# output. It doesn't resolve that kind of failure itself — see
# docs/user-guide/reference/deployment.md's "Pinning R package versions" section for the manual
# fallback — but once a working set of versions is installed, it locks them
# in so the real build (and every rebuild after) is reproducible.
args <- commandArgs(trailingOnly = TRUE)
project_dir <- if (length(args) >= 1) args[[1]] else "."
output <- if (length(args) >= 2) args[[2]] else file.path(project_dir, "renv.lock")
# A lockfile this tool made earlier, when the code has since started using more
# packages: its versions are kept and the new ones added.
previous <- if (length(args) >= 3) args[[3]] else NULL

# See install_deps.R for why both options are needed: rocker images point
# "CRAN" at a frozen Posit Package Manager snapshot, and renv prefers that
# over options("repos") unless explicitly overridden. Kept identical to
# install_deps.R, so the lockfile is resolved where the build installs from.
#
# Ready-built Linux packages rather than compiling every package from source,
# which is most of a 20-minute R build. Posit Package Manager builds CRAN for
# each Ubuntu release (Rocker's images are Ubuntu) and serves the build that
# matches this image's release; anything it hasn't built comes as source and
# compiles as before. "latest" is the rolling repository, so a recently
# released version is there too. It decides binary or source from the
# User-Agent, which has to name this R — R's default doesn't. Anything that
# isn't Ubuntu on x86_64 keeps the plain CRAN mirror.
cran_repo <- local({
  os <- tryCatch(readLines("/etc/os-release"), error = function(e) character())
  field <- function(key) {
    line <- grep(sprintf("^%s=", key), os, value = TRUE)
    if (length(line)) gsub('^[^=]*=|"', "", line[[1]]) else ""
  }
  codename <- field("VERSION_CODENAME")
  if (identical(field("ID"), "ubuntu") && nzchar(codename) &&
      identical(R.version$arch, "x86_64")) {
    sprintf("https://packagemanager.posit.co/cran/__linux__/%s/latest", codename)
  } else {
    "https://cloud.r-project.org"
  }
})
options(HTTPUserAgent = sprintf(
  "R/%s R (%s)", getRversion(),
  paste(getRversion(), R.version["platform"], R.version["arch"], R.version["os"])))
message("Installing R packages from ", cran_repo)
options(renv.config.repos.override = cran_repo)
options(repos = c(CRAN = cran_repo))

if (!requireNamespace("renv", quietly = TRUE)) install.packages("renv")

# Install into an isolated library rather than project_dir's own — this
# script only ever writes renv.lock into the project directory, not a full
# renv/ project scaffold or .Rprofile, so it doesn't leave anything behind
# that could surprise a local RStudio session opened against the project.
lib_dir <- tempfile("renv-lib-")
dir.create(lib_dir)
.libPaths(c(lib_dir, .libPaths()))

deps <- renv::dependencies(path = project_dir, progress = FALSE)
required <- unique(deps$Package)

# rocker/geospatial's pinned GDAL is fixed at whatever version it shipped
# with, but CRAN keeps releasing newer terra versions that assume a newer
# GDAL API (e.g. GDALMDArray::AsClassicDataset()'s 3-arg overload only
# exists in GDAL >= 3.8) — so blindly installing CRAN-latest terra can
# start failing to compile here with no change to the deployed project's
# own code, only to CRAN. Pin known-compatible versions instead of
# CRAN-latest for packages in this situation; see docs/user-guide/reference/deployment.md's
# "Pinning R package versions" section for how these were derived, and
# update this table if a newer BASE_IMAGE ships a newer GDAL.
KNOWN_COMPATIBLE_VERSIONS <- list(
  terra = list(min_gdal = "3.8.0", pinned_version = "1.8-5")
)

pin_incompatible_versions <- function(pkgs, lib_dir) {
  gdal_version <- suppressWarnings(tryCatch(
    system("gdal-config --version", intern = TRUE),
    error = function(e) NA_character_
  ))
  if (length(gdal_version) != 1 || is.na(gdal_version)) return(invisible())
  for (pkg in intersect(pkgs, names(KNOWN_COMPATIBLE_VERSIONS))) {
    spec <- KNOWN_COMPATIBLE_VERSIONS[[pkg]]
    if (package_version(gdal_version) < spec$min_gdal) {
      message(sprintf(
        "GDAL %s detected (< %s) -- pinning %s to %s, a version known to compile against it.",
        gdal_version, spec$min_gdal, pkg, spec$pinned_version
      ))
      renv::install(sprintf("%s@%s", pkg, spec$pinned_version), library = lib_dir, prompt = FALSE)
    }
  }
}
if (!is.null(previous)) {
  tryCatch(
    renv::restore(project = project_dir, library = lib_dir, lockfile = previous,
                  prompt = FALSE),
    error = function(e) stop("Couldn't install the versions already in renv.lock: ",
                             conditionMessage(e), "\nTo start afresh with current ",
                             "versions, delete renv.lock and publish again.", call. = FALSE)
  )
}
pin_incompatible_versions(setdiff(required, rownames(installed.packages(lib_dir))), lib_dir)

# install.packages() prints errors but returns normally (not an R error
# condition) on partial failure — e.g. a transient CRAN/mirror timeout — so
# retries are driven by checking what's still missing afterward, matching
# install_deps.R's pattern.
INSTALL_TRIES <- 3
INSTALL_RETRY_WAIT_SEC <- 15
for (attempt in seq_len(INSTALL_TRIES)) {
  pkgs <- setdiff(required, rownames(installed.packages()))
  if (length(pkgs) == 0) break
  tryCatch(
    install.packages(pkgs, lib = lib_dir, Ncpus = parallel::detectCores()),
    error = function(e) message("install.packages() attempt failed: ", conditionMessage(e))
  )
  if (length(setdiff(required, rownames(installed.packages()))) == 0) break
  if (attempt < INSTALL_TRIES) {
    message(sprintf("Some packages still missing after attempt %d/%d — retrying in %ds...",
                     attempt, INSTALL_TRIES, INSTALL_RETRY_WAIT_SEC))
    Sys.sleep(INSTALL_RETRY_WAIT_SEC)
  }
}

missing <- setdiff(required, rownames(installed.packages()))
if (length(missing) > 0) {
  stop("Failed to install required package(s) while generating renv.lock: ", paste(missing, collapse = ", "))
}

# Snapshot from every library on the path, not just lib_dir. A heavier
# BASE_IMAGE (rocker/geospatial ships shiny, sf, dplyr, leaflet and most of
# their dependencies) already satisfies most of `required`, so the loop above
# only installs the remainder into lib_dir — and a snapshot restricted to
# lib_dir then reports every package the image provided as "not installed"
# and aborts, failing every geospatial project that arrives without a lockfile.
renv::snapshot(
  project = project_dir,
  library = .libPaths(),
  lockfile = output,
  packages = required,
  prompt = FALSE
)
