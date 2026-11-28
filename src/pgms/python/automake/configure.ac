AC_PREREQ([2.72])
AC_INIT([twpython],[1.0])
AC_CONFIG_MACRO_DIR(m4)
TEA_INIT([3.6])

# Checks for programs.
AC_PROG_CC
AC_PROG_CXX
LT_INIT

UTD_AC_PATH_XTRA
#--------------------------------------------------------------------
# Load the tclConfig.sh file
#--------------------------------------------------------------------
TEA_PATH_TCLCONFIG
TEA_LOAD_TCLCONFIG

# See if threads are enabled
UTD_ENABLE_THREADS
UTD_ENABLE_SHARED
UTD_ENABLE_GRAPHICS
UTD_ENABLE_AUTOTOOLS

AX_CHECK_OPENSSL


# Checks for header files.
AC_FUNC_MALLOC
AC_FUNC_REALLOC
m4_warn([obsolete],
[your code may safely assume C89 semantics that RETSIGTYPE is void.
Remove this warning and the 'AC_CACHE_CHECK' when you adjust the code.])dnl
AC_CACHE_CHECK([return type of signal handlers],[ac_cv_type_signal],[AC_COMPILE_IFELSE(
[AC_LANG_PROGRAM([#include <sys/types.h>
#include <signal.h>
],
		 [return *(signal (0, 0)) (0) == 1;])],
		   [ac_cv_type_signal=int],
		   [ac_cv_type_signal=void])])
AC_DEFINE_UNQUOTED([RETSIGTYPE],[$ac_cv_type_signal],[Define as the return type of signal handlers
		    ('int' or 'void').])

m4_warn([obsolete],
[The preprocessor macro 'STDC_HEADERS' is obsolete.
  Except in unusual embedded environments, you can safely include all
  C89 headers unconditionally.])dnl
# Autoupdate added the next two lines to ensure that your configure
# script's behavior did not change.  They are probably safe to remove.
AC_CHECK_INCLUDES_DEFAULT
AC_PROG_EGREP


# Checks for typedefs, structures, and compiler characteristics.
AC_CHECK_HEADERS(stdarg.h)

# Checks for library functions.
AC_CHECK_FUNCS([memset])

AC_CHECK_PROG(MCC,imcc,imcc,"$CC")

UTD_ENABLE_AUTOTOOLS

AC_SUBST(CC)
AC_SUBST([with_openssl])
AC_CONFIG_FILES([
 	Makefile
])
AC_OUTPUT
UTD_MAKE_TIMESTAMP
