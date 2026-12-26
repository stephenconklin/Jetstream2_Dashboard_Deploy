# Detect and install whatever R packages a Shiny project needs, without the
# Dockerfile having to hardcode a package list per project.
#
# - If the project ships an renv.lock, restore exactly those pinned versions.
# - Otherwise, statically scan its .R/.Rmd files for library()/require()/
#   pkg::fn() usage (renv::dependencies() — no prior renv::init() needed)
#   and install whatever the base image doesn't already provide.
args <- commandArgs(trailingOnly = TRUE)
project_dir <- if (length(args) >= 1) args[[1]] else "."

# Many R base images (rocker/geospatial included) point the default "CRAN"
# repo at a Posit Package Manager snapshot frozen on the date the image was
# built. A renv.lock itself also embeds the exact repository URLs active at
# snapshot() time (its top-level "R"$"Repositories" section), and
# renv::restore() prefers that recorded URL over the session's options("repos")
# — so overriding options(repos = ...) alone has no effect on restore. A
# pinned package version released *after* whichever snapshot date is baked
# into either the image or the lockfile would otherwise 404 forever, no
# matter how long you wait. renv.config.repos.override forces renv to ignore
# both and use the rolling repository below for every lookup during restore().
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

if (!requireNamespace("renv", quietly = TRUE)) {
  install.packages("renv")
}

lockfile <- file.path(project_dir, "renv.lock")

# rocker/geospatial's pinned GDAL is fixed at whatever version it shipped
# with, but CRAN keeps releasing newer terra versions that assume a newer
# GDAL API (e.g. GDALMDArray::AsClassicDataset()'s 3-arg overload only
# exists in GDAL >= 3.8) — so a terra version newer than this table's
# entry can fail to compile here with no change to the deployed project's
# own code, only to CRAN. See docs/user-guide/reference/deployment.md's "Pinning R package
# versions" section for how these were derived, and update this table if a
# newer BASE_IMAGE ships a newer GDAL.
KNOWN_COMPATIBLE_VERSIONS <- list(
  terra = list(min_gdal = "3.8.0", pinned_version = "1.8-5")
)
gdal_version <- suppressWarnings(tryCatch(
  system("gdal-config --version", intern = TRUE),
  error = function(e) NA_character_
))
gdal_below <- function(min_gdal) {
  length(gdal_version) == 1 && !is.na(gdal_version) && package_version(gdal_version) < min_gdal
}

# install.packages()/renv::restore() print errors but return normally (not an
# R error condition) on partial failure — e.g. a transient CRAN/mirror
# timeout — so retries are driven by checking what's still missing
# afterward, not by catching an exception. Across many different projects,
# transient network hiccups during a multi-package install are common enough
# to be worth a few retries before failing the whole build.
INSTALL_TRIES <- 3
INSTALL_RETRY_WAIT_SEC <- 15

if (file.exists(lockfile)) {
  lock_packages <- renv::lockfile_read(lockfile)$Packages
  required <- names(lock_packages)

  # Packages present in a different version from the one pinned. The base image
  # brings many packages of its own and renv undoes a restore that fails part
  # way, so "is it installed?" says yes for a package that was never restored.
  # The first copy on the library path is the one R loads. package_version()
  # treats 1.8-5 and 1.8.5 alike. renv's own version doesn't matter here.
  wrong_versions <- function() {
    installed <- installed.packages()
    installed <- installed[!duplicated(installed[, "Package"]), "Version"]
    wrong <- character()
    for (pkg in setdiff(intersect(required, names(installed)), "renv")) {
      wanted <- lock_packages[[pkg]]$Version
      if (!is.null(wanted) && package_version(wanted) != package_version(installed[[pkg]])) {
        wrong <- c(wrong, sprintf("%s %s (got %s)", pkg, wanted, installed[[pkg]]))
      }
    }
    wrong
  }

  # A project-supplied lockfile is restored exactly as written — unlike the
  # no-lockfile branch below, nothing here overrides a version the project
  # explicitly pinned. But if it pins a newer terra than the version known
  # to compile against this image's GDAL, the renv::restore() below is
  # heading for the same compile failure 3 retries from now. Warn up front
  # so that's obvious immediately instead of after several minutes of
  # doomed retries.
  for (pkg in intersect(required, names(KNOWN_COMPATIBLE_VERSIONS))) {
    spec <- KNOWN_COMPATIBLE_VERSIONS[[pkg]]
    pinned_version <- lock_packages[[pkg]]$Version
    if (!is.null(pinned_version) && gdal_below(spec$min_gdal) &&
        package_version(pinned_version) > spec$pinned_version) {
      message(sprintf(
        paste(
          "Warning: this renv.lock pins %s %s, but GDAL %s (< %s) is available here —",
          "%s %s is the newest version confirmed to compile against it.",
          "If the restore below fails, see docs/user-guide/reference/deployment.md's 'Pinning R package",
          "versions' section to pin an older, compatible version by hand instead of",
          "waiting through the retries."
        ),
        pkg, pinned_version, gdal_version, spec$min_gdal, pkg, spec$pinned_version
      ))
    }
  }

  restore_error <- NULL
  for (attempt in seq_len(INSTALL_TRIES)) {
    restore_error <- tryCatch({
      renv::restore(project = project_dir, lockfile = lockfile, prompt = FALSE)
      NULL
    }, error = function(e) conditionMessage(e))
    if (!is.null(restore_error)) message("renv::restore() attempt failed: ", restore_error)
    if (length(setdiff(required, rownames(installed.packages()))) == 0 &&
        length(wrong_versions()) == 0) break
    if (attempt < INSTALL_TRIES) {
      message(sprintf("Some packages still missing after attempt %d/%d — retrying in %ds...",
                       attempt, INSTALL_TRIES, INSTALL_RETRY_WAIT_SEC))
      Sys.sleep(INSTALL_RETRY_WAIT_SEC)
    }
  }
} else {
  deps <- renv::dependencies(path = project_dir, progress = FALSE)
  required <- unique(deps$Package)

  # Pin known-compatible versions instead of CRAN-latest for packages in
  # this situation. (In normal operation this branch only runs if a
  # project genuinely has no renv.lock and the build_and_run.sh preflight
  # that would otherwise generate one was bypassed — see generate_lock.R
  # for the usual path, which does the same check.)
  for (pkg in intersect(required, names(KNOWN_COMPATIBLE_VERSIONS))) {
    spec <- KNOWN_COMPATIBLE_VERSIONS[[pkg]]
    if (gdal_below(spec$min_gdal)) {
      message(sprintf(
        "GDAL %s detected (< %s) -- pinning %s to %s, a version known to compile against it.",
        gdal_version, spec$min_gdal, pkg, spec$pinned_version
      ))
      renv::install(sprintf("%s@%s", pkg, spec$pinned_version), prompt = FALSE)
    }
  }

  for (attempt in seq_len(INSTALL_TRIES)) {
    pkgs <- setdiff(required, rownames(installed.packages()))
    if (length(pkgs) == 0) break
    tryCatch(
      install.packages(pkgs, Ncpus = parallel::detectCores()),
      error = function(e) message("install.packages() attempt failed: ", conditionMessage(e))
    )
    if (length(setdiff(required, rownames(installed.packages()))) == 0) break
    if (attempt < INSTALL_TRIES) {
      message(sprintf("Some packages still missing after attempt %d/%d — retrying in %ds...",
                       attempt, INSTALL_TRIES, INSTALL_RETRY_WAIT_SEC))
      Sys.sleep(INSTALL_RETRY_WAIT_SEC)
    }
  }
}

# install.packages()/renv::restore() print errors but exit 0 on partial
# failure, which would otherwise let `docker build` report success on a
# broken image. Fail loudly instead so the build itself fails.
missing <- setdiff(required, rownames(installed.packages()))
if (length(missing) > 0) {
  # renv undoes the whole restore when one package fails, so nearly all of them
  # are missing by now. What it stopped on is the useful part.
  if (file.exists(lockfile) && !is.null(restore_error)) {
    stop("Failed to install required package(s) from renv.lock: ", restore_error)
  }
  stop("Failed to install required package(s): ", paste(missing, collapse = ", "))
}
if (file.exists(lockfile) && length(wrong <- wrong_versions()) > 0) {
  stop("renv.lock asks for versions that couldn't be installed: ", paste(wrong, collapse = ", "),
       ". The messages above say why. Either change those versions in renv.lock, or delete ",
       "renv.lock to have a new one made with versions that install.")
}
