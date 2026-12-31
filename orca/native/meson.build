# SPDX-License-Identifier: GPL-2.0-or-later
project('silkthread-native', 'c',
  version: files('VERSION'),
  license: 'GPL-2.0-or-later',
  meson_version: '>= 1.1.0',
  default_options: ['warning_level=2', 'buildtype=debugoptimized', 'prefix=/usr'],
)

cc = meson.get_compiler('c')
link_args = cc.get_supported_link_arguments('-Wl,-z,relro', '-Wl,-z,now', '-Wl,-z,noexecstack')

# FreeRDP 3 names its plug-in directory in freerdp3.pc.
# As system headers: they use declarations of their own that they mark as deprecated.
freerdp = dependency('freerdp3', required: get_option('freerdp'), include_type: 'system')
winpr = dependency('winpr3', required: get_option('freerdp'), include_type: 'system')
if freerdp.found() and winpr.found()
  freerdp_directory = get_option('freerdp_plugin_dir')
  if freerdp_directory == ''
    freerdp_directory = freerdp.get_variable('plugindir')
  endif
  shared_library('silkthread-client', 'freerdp/silkthread_dvc.c',
    dependencies: [freerdp, winpr, dependency('threads')],
    override_options: ['c_std=c11'],
    link_args: link_args,
    install: true,
    install_dir: freerdp_directory,
  )
  summary('FreeRDP add-in', freerdp_directory)
endif

# A driver fits exactly the BRLTTY whose headers it was built with. Few distributions
# install them; elsewhere they come from the configured source of the same version.
brltty = dependency('brltty', required: false)
brltty_source = get_option('brltty_source')
if brltty_source != ''
  brltty_args = ['-I' + brltty_source, '-I' + brltty_source / 'Headers']
elif brltty.found()
  brltty_args = ['-I' + brltty.get_variable('include_directory')]
else
  brltty_args = []
endif
brltty_args += ['-DHAVE_CONFIG_H', '-D_GNU_SOURCE']
have_headers = cc.compiles('#include "prologue.h"\n#include "brl_cmds.h"',
  args: brltty_args, name: 'BRLTTY driver headers')
if get_option('brltty').enabled() and not have_headers
  error('BRLTTY\'s driver headers are not installed: set -Dbrltty_source, see README.md')
endif
if have_headers and not get_option('brltty').disabled()
  brltty_directory = get_option('brltty_driver_dir')
  if brltty_directory == ''
    brltty_directory = brltty.found() ? brltty.get_variable('drivers_directory') \
      : get_option('prefix') / get_option('libdir') / 'brltty'
  endif
  shared_library('brlttybst', 'brltty/braille.c',
    c_args: brltty_args + [
      '-DDRIVER_CODE=st', '-DDRIVER_NAME=SilkThread',
      '-DDRIVER_VERSION="@0@"'.format(meson.project_version()),
      '-DDRIVER_COMMENT="display of the connected computer"',
      '-DDRIVER_DEVELOPERS="Emanuel Helms <emanuel@helmsaccess.de>"',
    ],
    override_options: ['c_std=gnu11'],
    link_args: link_args,
    install: true,
    install_dir: brltty_directory,
  )
  summary('BRLTTY driver', brltty_directory)
endif
