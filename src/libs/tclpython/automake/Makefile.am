## Process this file with automake to produce Makefile.in



lib_LTLIBRARIES = libutdtools_tclpython.la 
libutdtools_tclpython_la_SOURCES = \
	src/py.c \
	src/twpython.c

libutdtools_tclpython_la_LDFLAGS = -version-info 1:0:0

UTDTOOLSLIB = @prefix@/lib/${UTDTOOLSOS}

libutdtools_tclpython_la_LIBADD = \
  -L$(UTDTOOLSLIB)/python.3.12.16/lib \
  -lpython3.12 \
  -L$(UTDTOOLSLIB) \
  -lutd 


ACLOCAL_AMFLAGS=-I m4

AM_CPPFLAGS =\
	-I.\
	-I@abs_srcdir@/src \
        -I@abs_top_builddir@/../../utd/automake/src \
	-I@UTDTOOLS_ROOT_ENV_VARIABLE@/include \
	-I@libdir@/python.3.12.16/include \
	-I@abs_builddir@/../../../pgms/python/automake

# Need to store off config data for other programs
# Now done in top level configure.

AM_CFLAGS = -g $(X_CFLAGS) -DDEBUG

AM_CXXFLAGS = -g $(X_CFLAGS)

CC=@MCC@

clean-local:
	-rm -rf *~ autom4* *.dSYM

distclean-local:
	-rm -rf .deps
