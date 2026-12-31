#!/bin/sh
# Runs in a fresh container of the distribution, started by tools/build_native.py:
# installs the build tools, takes BRLTTY's driver headers from the distribution and builds
# the packages from /source.tar.gz into /out. $1 is the tag for the package names.
set -eu
mkdir -p /build/source /build/work
cd /build
tar xf /source.tar.gz -C source --strip-components=1
. /etc/os-release
case "$ID" in
opensuse*)
    zypper -nq install --no-recommends brltty gcc make meson tcl rpm-build python3 pkgconf \
        'pkgconfig(freerdp3)' 'pkgconfig(winpr3)'
    zypper -nq --plus-content source source-install --no-build-deps brltty
    version=$(rpm -q --qf '%{VERSION}' brltty)
    set -- rpm --tag "$1" --brltty-source "/usr/src/packages/SOURCES/brltty-$version.tar.xz" ;;
fedora)
    dnf -yq install brltty gcc meson rpm-build python3 freerdp-devel libwinpr-devel brlapi-devel
    version=$(rpm -q --qf '%{VERSION}' brltty)
    set -- rpm --tag "$1" ;;
debian)
    export DEBIAN_FRONTEND=noninteractive
    sed -i 's/^Types: deb$/Types: deb deb-src/' /etc/apt/sources.list.d/*.sources
    apt-get -qq update
    apt-get -qqy install --no-install-recommends brltty build-essential debhelper freerdp3-dev \
        libwinpr3-dev meson pkgconf python3 tcl zlib1g-dev >/dev/null
    apt-get -qq source brltty
    version=$(dpkg-query -W -f '${source:Upstream-Version}' brltty)
    set -- deb --tag "$1" --brltty-source "brltty-$version" ;;
arch)
    pacman -Syu --noconfirm --noprogressbar base-devel meson python freerdp brltty >/dev/null
    version=$(pacman -Q brltty | sed 's/.* \(.*\)-.*/\1/')
    # makepkg refuses to run as root.
    useradd builder
    chown -R builder /build
    setpriv --reuid=builder --clear-groups python3 source/build_packages.py arch \
        --brltty-version "$version" --output packages --work work
    cp packages/* /out
    exit ;;
esac
python3 source/build_packages.py "$@" --brltty-version "$version" --output /out --work work
