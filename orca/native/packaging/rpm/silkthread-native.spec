# SPDX-License-Identifier: GPL-2.0-or-later
# For openSUSE and Fedora. Built by build_packages.py, which sets the versions; without
# brltty_version there is no package silkthread-brltty. brltty_source says that the archive has
# the source of BRLTTY, because the distribution does not package the driver headers.
Name:           silkthread-native
Version:        %{silkthread_version}
Release:        1%{?dist}
Summary:        Native parts of SilkThread for Orca
License:        GPL-2.0-or-later
URL:            https://github.com/helmsaccess/SilkThread
Source0:        SilkThread-native-%{silkthread_source_version}.tar.gz
%if 0%{?brltty_version:1}
%if 0%{?brltty_source:1}
BuildRequires:  make
BuildRequires:  tcl
%else
BuildRequires:  pkgconfig(brltty) = %{brltty_version}
%endif
%endif
BuildRequires:  gcc
BuildRequires:  meson >= 1.1.0
BuildRequires:  pkgconfig(freerdp3)
BuildRequires:  pkgconfig(winpr3)

%description
Native parts of SilkThread for Orca, which is installed separately.

%package -n silkthread-freerdp
Summary:        FreeRDP add-in that carries SilkThread's speech and braille
# The add-in of Orca Remote, which SilkThread replaces.
Obsoletes:      orca-remote-freerdp < 1

%description -n silkthread-freerdp
Channel add-in for FreeRDP 3 (xfreerdp /dvc:silkthread). It passes the speech
and braille of a remote computer to SilkThread for Orca, which is installed
separately. Without a running SilkThread session it refuses the channels.

%if 0%{?brltty_version:1}
%package -n silkthread-brltty
Summary:        BRLTTY driver for the braille display of a SilkThread session
Requires:       brltty = %{brltty_version}

%description -n silkthread-brltty
Braille driver "st" for BRLTTY. In a remote desktop session it stands for the
braille display of the connected computer. SilkThread for Orca, which is
installed separately, starts BRLTTY with it for the session's user only.
%endif

%prep
%setup -q -n SilkThread-native-%{silkthread_source_version}

%build
%if 0%{?brltty_source:1}
(cd brltty-source && ./configure --quiet --disable-api --disable-x \
    --disable-gpm --disable-speech-support --disable-i18n)
%endif
%if 0%{?brltty_version:1}
%meson -Dwerror=true -Dfreerdp=enabled -Dbrltty=enabled \
    %{?brltty_source:-Dbrltty_source=$PWD/brltty-source} -Dbrltty_driver_dir=%{_libdir}/brltty
%else
%meson -Dwerror=true -Dfreerdp=enabled -Dbrltty=disabled
%endif
%meson_build

%install
%meson_install

%files -n silkthread-freerdp
%license LICENSE
%dir %{_libdir}/freerdp3
%{_libdir}/freerdp3/libsilkthread-client.so

%if 0%{?brltty_version:1}
%files -n silkthread-brltty
%license LICENSE
%{_libdir}/brltty/libbrlttybst.so
%endif
