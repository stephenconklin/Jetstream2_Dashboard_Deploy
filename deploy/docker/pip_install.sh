#!/bin/sh
# Installs a project's requirements.txt, then any packages named as arguments
# (gunicorn, for Dash). Shared by the three Python Dockerfiles.
set -e

# Old exact-pinned requirements.txt files (e.g. a `pip freeze` from a few
# years back) often carry sdists whose setup.py assumes `pkg_resources` is
# importable; setuptools dropped it in 81.0 (2025-06). pip builds each sdist
# with the newest setuptools whatever the project pins, so hold it below that.
#
# Newer pip can constrain builds alone. Older pip only has PIP_CONSTRAINT,
# which also applies to the project's own packages, so it can't be used when
# the project asks for a setuptools of its own: pip refuses the contradiction.
constraints=/tmp/build-constraints.txt
echo 'setuptools<81' > "$constraints"
if pip install --help | grep -q -- '--build-constraint'; then
  export PIP_BUILD_CONSTRAINT="$constraints"
elif ! find . -maxdepth 3 -name '*.txt' -size -1024k \
         -exec grep -qiE '^[[:space:]]*setuptools([^a-z0-9_-]|$)' {} \; -print | grep -q .; then
  export PIP_CONSTRAINT="$constraints"
fi

pip install --no-cache-dir -r requirements.txt

# A separate command: a requirements.txt with hashes puts pip in a mode where
# every package on the command line must have one too.
for package in "$@"; do
  pip install --no-cache-dir "$package"
done
rm -f "$constraints"
