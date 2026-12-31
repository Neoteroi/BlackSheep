"""
This file is used to specify Python extensions, which are used when using Cython.
Extensions are used only if the current runtime is CPython and only if there is not an
environment variable: `BLACKSHEEP_NO_EXTENSIONS=1`.
The logic is to support PyPy. See:
https://github.com/Neoteroi/BlackSheep/issues/539#issuecomment-2888631226

If the generated C files are missing, or compiling them fails, the package is
installed without extensions (pure-Python), unless the environment variable
`BLACKSHEEP_REQUIRE_EXTENSIONS=1` is set, in which case the build fails. Release
builds set it to ensure published binary wheels always include the extensions.
"""

import os
import platform
import sys

from setuptools import Extension, setup
from setuptools.command.build_ext import build_ext

COMPILE_ARGS = ["-O2"]

# Check for environment variable to skip extensions
skip_ext = os.environ.get("BLACKSHEEP_NO_EXTENSIONS", "0") == "1"
require_ext = os.environ.get("BLACKSHEEP_REQUIRE_EXTENSIONS", "0") == "1"


def _warn(message: str) -> None:
    print(f"WARNING: {message}", file=sys.stderr)


class OptionalBuildExt(build_ext):
    """
    Builds the C extensions, falling back to the pure-Python implementation if
    compilation fails, unless BLACKSHEEP_REQUIRE_EXTENSIONS=1.

    Extensions depend on each other's C types, so it is all or nothing: if any
    extension fails to build, the ones already built are removed.
    """

    def run(self):
        try:
            super().run()
        except Exception as exc:
            if require_ext:
                raise
            self._remove_built_extensions()
            _warn(
                f"Failed to build BlackSheep C extensions ({exc}); "
                "installing the pure-Python implementation."
            )

    def _remove_built_extensions(self):
        for ext in self.extensions:
            for path in (
                self.get_ext_fullpath(ext.name),
                os.path.join(self.build_lib, self.get_ext_filename(ext.name)),
            ):
                if os.path.exists(path):
                    os.remove(path)


if platform.python_implementation() == "CPython" and not skip_ext:
    ext_modules = [
        Extension(
            "blacksheep.url",
            ["blacksheep/url.c"],
            extra_compile_args=COMPILE_ARGS,
        ),
        Extension(
            "blacksheep.exceptions",
            ["blacksheep/exceptions.c"],
            extra_compile_args=COMPILE_ARGS,
        ),
        Extension(
            "blacksheep.headers",
            ["blacksheep/headers.c"],
            extra_compile_args=COMPILE_ARGS,
        ),
        Extension(
            "blacksheep.cookies",
            ["blacksheep/cookies.c"],
            extra_compile_args=COMPILE_ARGS,
        ),
        Extension(
            "blacksheep.contents",
            ["blacksheep/contents.c"],
            extra_compile_args=COMPILE_ARGS,
        ),
        Extension(
            "blacksheep.messages",
            ["blacksheep/messages.c"],
            extra_compile_args=COMPILE_ARGS,
        ),
        Extension(
            "blacksheep.scribe",
            ["blacksheep/scribe.c"],
            extra_compile_args=COMPILE_ARGS,
        ),
        Extension(
            "blacksheep.baseapp",
            ["blacksheep/baseapp.c"],
            extra_compile_args=COMPILE_ARGS,
        ),
    ]
else:
    ext_modules = []

missing_sources = [
    source
    for ext in ext_modules
    for source in ext.sources
    if not os.path.exists(source)
]

if missing_sources:
    if require_ext:
        raise RuntimeError(
            "BLACKSHEEP_REQUIRE_EXTENSIONS=1 but C sources are missing: "
            + ", ".join(missing_sources)
            + ". Generate them with Cython first (make cyt)."
        )
    _warn(
        "C sources for BlackSheep extensions are missing ("
        + ", ".join(missing_sources)
        + "); installing the pure-Python implementation."
    )
    ext_modules = []

setup(ext_modules=ext_modules, cmdclass={"build_ext": OptionalBuildExt})
