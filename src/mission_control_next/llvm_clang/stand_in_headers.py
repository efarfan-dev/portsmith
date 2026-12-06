"""Small stand-ins for system headers, so a file can be read as another computer's compiler would read it.

This computer has no system headers for the other one, so reading used to stop at `#include <stdio.h>`.
These hold only declarations, written here from the C standard. Type sizes come from Clang itself,
which knows them for every computer we support. Nothing here is built, linked or given to a project.

A header that the other computer really does not have gets a stand-in that says so (NOT_HERE).
"""

import re
from typing import Iterable

from mission_control_next.llvm_clang import stand_in_cpp

NOT_HERE = "PORTSMITH_NOT_HERE"
SAVED = "portsmith_saved"
UNIX_PATH = "PORTSMITH_UNIX_PATH"
TEXT_MODE = "PORTSMITH_TEXT_MODE"
ONE_SLASH = "PORTSMITH_ONE_SLASH"
OWN_WORDS = (UNIX_PATH, TEXT_MODE, ONE_SLASH)  # what our own declarations say, through Clang

_PATH = "const char *"
# `fwrite(p, ...)` is read as `fwrite((<compare p with a type of ours>, p), ...)`. Clang then names the
# type of p, which is how we learn what is saved as raw bytes. It also works in `std::fwrite(...)`.
_RAW = "#define {0}(p, s, n, f) {0}(((void)((const struct %s *)0 == (p)), (p)), s, n, f)\n" % SAVED
_TEXT = "(mode[0] == 'r' || mode[0] == 'w' || mode[0] == 'a') && mode[1] != 'b' && (mode[1] == 0 || mode[2] != 'b')"
_SAYS = ' __attribute__((diagnose_if({0}, "{1}", "warning")))'

_FUNCTIONS = {
    "stdio.h": """
        int printf(const char *, ...); int fprintf(FILE *, const char *, ...); int sprintf(char *, const char *, ...);
        int snprintf(char *, size_t, const char *, ...); int vprintf(const char *, va_list);
        int vfprintf(FILE *, const char *, va_list); int vsprintf(char *, const char *, va_list);
        int vsnprintf(char *, size_t, const char *, va_list); int scanf(const char *, ...);
        int fscanf(FILE *, const char *, ...); int sscanf(const char *, const char *, ...);
        int vsscanf(const char *, const char *, va_list); int fclose(FILE *); int fflush(FILE *);
        FILE *freopen(const char *, const char *, FILE *); FILE *tmpfile(void); char *tmpnam(char *);
        int fgetc(FILE *); char *fgets(char *, int, FILE *); int fputc(int, FILE *); int fputs(const char *, FILE *);
        int getc(FILE *); int getchar(void); int putc(int, FILE *); int putchar(int); int puts(const char *);
        int ungetc(int, FILE *); size_t fread(void *, size_t, size_t, FILE *);
        size_t fwrite(const void *, size_t, size_t, FILE *); int fseek(FILE *, long, int); long ftell(FILE *);
        void rewind(FILE *); int fgetpos(FILE *, fpos_t *); int fsetpos(FILE *, const fpos_t *); int feof(FILE *);
        int ferror(FILE *); void clearerr(FILE *); void perror(const char *); int remove(const char *);
        int rename(const char *, const char *); void setbuf(FILE *, char *); int setvbuf(FILE *, char *, int, size_t);
    """,
    "stdlib.h": """
        void *malloc(size_t); void *calloc(size_t, size_t); void *realloc(void *, size_t); void free(void *);
        void abort(void); void exit(int); void _Exit(int); int atexit(void (*)(void)); char *getenv(const char *);
        int system(const char *); int atoi(const char *); long atol(const char *); long long atoll(const char *);
        double atof(const char *); long strtol(const char *, char **, int);
        unsigned long strtoul(const char *, char **, int); long long strtoll(const char *, char **, int);
        unsigned long long strtoull(const char *, char **, int); float strtof(const char *, char **);
        double strtod(const char *, char **); long double strtold(const char *, char **); int rand(void);
        void srand(unsigned int); int abs(int); long labs(long); long long llabs(long long);
        void qsort(void *, size_t, size_t, int (*)(const void *, const void *));
        void *bsearch(const void *, const void *, size_t, size_t, int (*)(const void *, const void *));
        div_t div(int, int); ldiv_t ldiv(long, long); lldiv_t lldiv(long long, long long);
        int mblen(const char *, size_t); int mbtowc(wchar_t *, const char *, size_t); int wctomb(char *, wchar_t);
        size_t mbstowcs(wchar_t *, const char *, size_t); size_t wcstombs(char *, const wchar_t *, size_t);
    """,
    "string.h": """
        void *memcpy(void *, const void *, size_t); void *memmove(void *, const void *, size_t);
        void *memset(void *, int, size_t); int memcmp(const void *, const void *, size_t);
        char *strcpy(char *, const char *); char *strncpy(char *, const char *, size_t);
        char *strcat(char *, const char *); char *strncat(char *, const char *, size_t);
        int strcmp(const char *, const char *); int strncmp(const char *, const char *, size_t);
        int strcoll(const char *, const char *); size_t strxfrm(char *, const char *, size_t);
        size_t strlen(const char *); size_t strspn(const char *, const char *);
        size_t strcspn(const char *, const char *); char *strtok(char *, const char *); char *strerror(int);
    """,
    "ctype.h": " ".join(
        "int %s(int);" % name
        for name in "isalnum isalpha isblank iscntrl isdigit isgraph islower isprint ispunct isspace isupper "
        "isxdigit tolower toupper".split()
    ),
    "time.h": """
        time_t time(time_t *); clock_t clock(void); double difftime(time_t, time_t); time_t mktime(struct tm *);
        struct tm *localtime(const time_t *); struct tm *gmtime(const time_t *); char *asctime(const struct tm *);
        char *ctime(const time_t *); size_t strftime(char *, size_t, const char *, const struct tm *);
    """,
    "math.h": " ".join(
        "double {0}(double); float {0}f(float); long double {0}l(long double);".format(name)
        for name in "acos asin atan cos sin tan acosh asinh atanh cosh sinh tanh exp exp2 expm1 log log10 log1p log2 "
        "logb cbrt fabs sqrt erf erfc lgamma tgamma ceil floor nearbyint rint round trunc".split()
    )
    + " ".join(
        "double {0}(double, double); float {0}f(float, float); long double {0}l(long double, long double);".format(name)
        for name in "atan2 pow fmod remainder copysign nextafter hypot fdim fmax fmin".split()
    )
    + """
        double fma(double, double, double); float fmaf(float, float, float); double ldexp(double, int);
        float ldexpf(float, int); double frexp(double, int *); float frexpf(float, int *);
        double modf(double, double *); float modff(float, float *); double scalbn(double, int);
        long lrint(double); long lrintf(float); long long llrint(double); long long llrintf(float);
        long lround(double); long lroundf(float); long long llround(double); long long llroundf(float);
        double nan(const char *); float nanf(const char *); int ilogb(double);
    """,
    "wchar.h": """
        size_t wcslen(const wchar_t *); wchar_t *wcscpy(wchar_t *, const wchar_t *);
        wchar_t *wcsncpy(wchar_t *, const wchar_t *, size_t); wchar_t *wcscat(wchar_t *, const wchar_t *);
        int wcscmp(const wchar_t *, const wchar_t *); int wcsncmp(const wchar_t *, const wchar_t *, size_t);
        int wprintf(const wchar_t *, ...); int fwprintf(FILE *, const wchar_t *, ...);
        size_t mbrtowc(wchar_t *, const char *, size_t, mbstate_t *); size_t wcrtomb(char *, wchar_t, mbstate_t *);
        long wcstol(const wchar_t *, wchar_t **, int);
    """,
    "locale.h": "char *setlocale(int, const char *); struct lconv *localeconv(void);",
    "signal.h": "void (*signal(int, void (*)(int)))(int); int raise(int);",
    "setjmp.h": "void longjmp(jmp_buf, int);",
    "errno.h": "",
    "assert.h": "",
}
# What the same headers also have on Linux and macOS, and headers that only those have.
_ALSO_ON_UNIX = {
    "stdio.h": """
        int fileno(FILE *); FILE *fdopen(int, const char *); FILE *popen(const char *, const char *);
        int pclose(FILE *); long getline(char **, size_t *, FILE *); int fseeko(FILE *, off_t, int);
        off_t ftello(FILE *); int vasprintf(char **, const char *, va_list);
    """,
    "stdlib.h": """
        int setenv(const char *, const char *, int); int unsetenv(const char *); int mkstemp(char *);
        char *realpath(const char *, char *); int posix_memalign(void **, size_t, size_t); int rand_r(unsigned int *);
        double drand48(void); void srand48(long); long random(void); void srandom(unsigned int);
    """,
    "string.h": """
        char *strdup(const char *); char *strndup(const char *, size_t); char *strtok_r(char *, const char *, char **);
        size_t strnlen(const char *, size_t); char *stpcpy(char *, const char *); char *strsignal(int);
        int strcasecmp(const char *, const char *); int strncasecmp(const char *, const char *, size_t);
    """,
    "time.h": """
        struct tm *localtime_r(const time_t *, struct tm *); struct tm *gmtime_r(const time_t *, struct tm *);
        int clock_gettime(int, struct timespec *); int nanosleep(const struct timespec *, struct timespec *);
        time_t timegm(struct tm *);
    """,
    "unistd.h": """
        ssize_t read(int, void *, size_t); ssize_t write(int, const void *, size_t); int close(int);
        off_t lseek(int, off_t, int); int isatty(int); int usleep(unsigned int); unsigned int sleep(unsigned int);
        pid_t getpid(void); pid_t fork(void); int unlink(const char *); int access(const char *, int);
        long sysconf(int); int pipe(int *); int dup2(int, int); int ftruncate(int, off_t); int fsync(int);
        char *getcwd(char *, size_t); int chdir(const char *); int rmdir(const char *); void _exit(int);
        int getopt(int, char *const *, const char *); uid_t getuid(void); int gethostname(char *, size_t);
    """,
    "fcntl.h": "int open(const char *, int, ...); int fcntl(int, int, ...); int creat(const char *, mode_t);",
    "sys/stat.h": """
        int stat(const char *, struct stat *); int fstat(int, struct stat *); int lstat(const char *, struct stat *);
        int mkdir(const char *, mode_t); int chmod(const char *, mode_t);
    """,
    "sys/mman.h": """
        void *mmap(void *, size_t, int, int, int, off_t); int munmap(void *, size_t); int msync(void *, size_t, int);
        int mprotect(void *, size_t, int); int madvise(void *, size_t, int);
    """,
    "sys/time.h": "int gettimeofday(struct timeval *, void *);",
}
_BEFORE_ON_UNIX = {
    "unistd.h": "#define STDIN_FILENO 0\n#define STDOUT_FILENO 1\n#define STDERR_FILENO 2\n#define _SC_PAGESIZE 30\n"
    "#define _SC_PAGE_SIZE 30\n#define _SC_NPROCESSORS_ONLN 84\n#define F_OK 0\n#define X_OK 1\n#define W_OK 2\n"
    "#define R_OK 4\n#include <sys/types.h>\n#ifndef SEEK_SET\n#define SEEK_SET 0\n#define SEEK_CUR 1\n#define SEEK_END 2\n"
    "#endif\nextern char *optarg;\nextern int optind, opterr, optopt;\n",
    "fcntl.h": "#include <sys/types.h>\n#define O_RDONLY 0\n#define O_WRONLY 1\n#define O_RDWR 2\n#define O_CREAT 64\n"
    "#define O_EXCL 128\n#define O_TRUNC 512\n#define O_APPEND 1024\n#define O_NONBLOCK 2048\n#define O_CLOEXEC 524288\n"
    "#define F_GETFL 3\n#define F_SETFL 4\n#define F_GETFD 1\n#define F_SETFD 2\n",
    "sys/stat.h": "#include <sys/types.h>\n#include <time.h>\nstruct stat { mode_t st_mode; uid_t st_uid; gid_t st_gid; "
    "off_t st_size; time_t st_atime, st_mtime, st_ctime; };\n#define S_IFMT 0170000\n#define S_IFDIR 0040000\n"
    "#define S_IFREG 0100000\n#define S_ISDIR(m) (((m) & S_IFMT) == S_IFDIR)\n"
    "#define S_ISREG(m) (((m) & S_IFMT) == S_IFREG)\n#define S_IRUSR 0400\n#define S_IWUSR 0200\n#define S_IXUSR 0100\n"
    "#define S_IRWXU 0700\n#define S_IRGRP 0040\n#define S_IWGRP 0020\n#define S_IROTH 0004\n#define S_IWOTH 0002\n",
    "sys/mman.h": "#include <sys/types.h>\n#define PROT_NONE 0\n#define PROT_READ 1\n#define PROT_WRITE 2\n"
    "#define PROT_EXEC 4\n#define MAP_SHARED 1\n#define MAP_PRIVATE 2\n#define MAP_FIXED 16\n#define MAP_ANONYMOUS 32\n"
    "#define MAP_ANON 32\n#define MAP_FAILED ((void *)-1)\n#define MS_ASYNC 1\n#define MS_SYNC 4\n",
    "sys/time.h": "#include <sys/types.h>\n#include <time.h>\nstruct timeval { time_t tv_sec; int tv_usec; };\n",
}
# Written for C and for C++, where the two differ in whether what is returned can be changed.
_SEARCHES = """
#ifdef __cplusplus
extern "C++" {
#define PORTSMITH_SEARCH(name, type, other) const type *name(const type *, other); type *name(type *, other);
#else
#define PORTSMITH_SEARCH(name, type, other) type *name(const type *, other);
#endif
PORTSMITH_SEARCH(strchr, char, int)
PORTSMITH_SEARCH(strpbrk, char, const char *)
PORTSMITH_SEARCH(strstr, char, const char *)
#ifdef __cplusplus
const char *strrchr(const char *text, int wanted)%(slash)s;
char *strrchr(char *text, int wanted)%(slash)s;
const void *memchr(const void *, int, size_t);
void *memchr(void *, int, size_t);
}
#else
char *strrchr(const char *text, int wanted)%(slash)s;
void *memchr(const void *, int, size_t);
#endif
""" % {
    "slash": _SAYS.format("wanted == '/'", ONE_SLASH)
}
_BEFORE = {
    "stdio.h": "#include <stdarg.h>\ntypedef struct portsmith_file FILE;\ntypedef struct { long long at; } fpos_t;\n"
    "struct " + SAVED + ";\n#define EOF (-1)\n#define BUFSIZ 8192\n#define FILENAME_MAX 260\n#define FOPEN_MAX 16\n"
    "#define L_tmpnam 20\n#define TMP_MAX 238328\n#define SEEK_SET 0\n#define SEEK_CUR 1\n#define SEEK_END 2\n"
    "#define _IOFBF 0\n#define _IOLBF 1\n#define _IONBF 2\n"
    "extern FILE *stdin, *stdout, *stderr;\n#define stdin stdin\n#define stdout stdout\n#define stderr stderr\n",
    "stdlib.h": "typedef struct { int quot, rem; } div_t;\ntypedef struct { long quot, rem; } ldiv_t;\n"
    "typedef struct { long long quot, rem; } lldiv_t;\n#define EXIT_SUCCESS 0\n#define EXIT_FAILURE 1\n"
    "#define RAND_MAX 32767\n#define MB_CUR_MAX 4\n",
    "time.h": "typedef PORTSMITH_TIME time_t;\ntypedef long clock_t;\n#define CLOCKS_PER_SEC ((clock_t)1000000)\n"
    "struct tm { int tm_sec, tm_min, tm_hour, tm_mday, tm_mon, tm_year, tm_wday, tm_yday, tm_isdst; };\n"
    "struct timespec { time_t tv_sec; long tv_nsec; };\n",
    "math.h": "typedef float float_t;\ntypedef double double_t;\n#define HUGE_VAL __builtin_huge_val()\n"
    '#define HUGE_VALF __builtin_huge_valf()\n#define INFINITY __builtin_inff()\n#define NAN __builtin_nanf("")\n'
    "#define M_PI 3.14159265358979323846\n#define M_E 2.7182818284590452354\n#define M_SQRT2 1.41421356237309504880\n"
    "#ifndef __cplusplus\n#define isnan(x) __builtin_isnan(x)\n#define isinf(x) __builtin_isinf(x)\n"
    "#define isfinite(x) __builtin_isfinite(x)\n#define isnormal(x) __builtin_isnormal(x)\n"
    "#define signbit(x) __builtin_signbit(x)\n#endif\n",
    "wchar.h": "#include <stdio.h>\ntypedef __WINT_TYPE__ wint_t;\ntypedef struct { int state[2]; } mbstate_t;\n"
    "#define WEOF ((wint_t)-1)\n#ifndef WCHAR_MAX\n#define WCHAR_MAX __WCHAR_MAX__\n#endif\n",
    "locale.h": "struct lconv { char *decimal_point, *thousands_sep; };\n#define LC_ALL 0\n#define LC_COLLATE 1\n"
    "#define LC_CTYPE 2\n#define LC_MONETARY 3\n#define LC_NUMERIC 4\n#define LC_TIME 5\n",
    "signal.h": "typedef int sig_atomic_t;\n#define SIG_DFL ((void (*)(int))0)\n#define SIG_IGN ((void (*)(int))1)\n"
    "#define SIG_ERR ((void (*)(int))-1)\n#define SIGINT 2\n#define SIGILL 4\n#define SIGABRT 6\n#define SIGFPE 8\n"
    "#define SIGSEGV 11\n#define SIGTERM 15\n",
    "setjmp.h": "typedef long long jmp_buf[32];\n#define setjmp(state) __builtin_setjmp((void **)(state))\n",
    "errno.h": "extern int portsmith_errno;\n#define errno portsmith_errno\n#define ERANGE 34\n#define EDOM 33\n"
    "#define EILSEQ 84\n#define ENOENT 2\n#define EINTR 4\n#define EIO 5\n#define EAGAIN 11\n#define ENOMEM 12\n"
    "#define EACCES 13\n#define EEXIST 17\n#define EINVAL 22\n",
    "string.h": "",
    "ctype.h": "",
}
_ASSERT = (
    "#undef assert\n#ifdef NDEBUG\n#define assert(e) ((void)0)\n#else\n#define assert(e) ((void)((e) ? 0 : 0))\n#endif\n"
    "#ifndef __cplusplus\n#undef static_assert\n#define static_assert _Static_assert\n#endif\n"
)
_INTEGERS = "#pragma once\n#include <stdint.h>\n" + "".join(
    "#define %s%s%s __%sINT%s_FMT%s__\n" % (kind, letter, size, "U" if letter in "ouxX" else "", inner, letter)
    for kind, letters in (("PRI", "dioxuX"), ("SCN", "dioxu"))
    for letter in letters
    for size, inner in [(s, s) for s in ("8", "16", "32", "64", "MAX", "PTR")]
    + [(family + s, "_%s%s" % (family, s)) for family in ("LEAST", "FAST") for s in ("8", "16", "32", "64")]
)

# C++ names for the C headers. Every other C++ header is one file with the parts of the library used most.
CPP = "portsmith_std"
_CPP = """algorithm any array atomic barrier bit bitset charconv chrono codecvt compare complex concepts
    condition_variable coroutine deque exception execution filesystem format forward_list fstream functional
    future initializer_list iomanip ios iosfwd iostream istream iterator latch limits list locale map memory
    memory_resource mutex new numbers numeric optional ostream queue random ranges ratio regex scoped_allocator
    semaphore set shared_mutex source_location span sstream stack stdexcept stop_token streambuf string
    string_view strstream system_error thread tuple type_traits typeindex typeinfo unordered_map unordered_set
    utility valarray variant vector version""".split()
_WRAPPED = "stdio stdlib string ctype time math wchar locale signal setjmp errno assert".split()
_FROM_CLANG = "stdint stddef limits float stdarg inttypes".split()
_TYPES = {
    "stdio": "FILE fpos_t size_t", "stdlib": "size_t div_t ldiv_t lldiv_t", "string": "size_t",
    "time": "time_t clock_t size_t tm", "wchar": "wint_t mbstate_t size_t", "locale": "lconv",
    "signal": "sig_atomic_t", "setjmp": "jmp_buf", "stddef": "size_t ptrdiff_t", "stdarg": "va_list",
    "stdint": " ".join(
        ["%sint%d_t" % (sign, bits) for sign in ("", "u") for bits in (8, 16, 32, 64)]
        + ["intptr_t", "uintptr_t", "intmax_t", "uintmax_t"]
    ),
}  # fmt: skip


def _declared(text: str) -> list[str]:
    """The names of the functions a list of declarations declares."""
    found = []
    for declaration in text.split(";"):
        name = re.search(r"\(\*(\w+)\(|(\w+)\(", declaration)
        if name:
            found.append(name[1] or name[2])
    return found


def _wrapper(name: str) -> str:
    """`<cstdio>` and the like: the C header, with its names in namespace std as well."""
    names = [n for n in _TYPES.get(name, "").split()] + _declared(_FUNCTIONS.get(name + ".h", ""))
    if name == "stdio":
        names.append("fopen")
    if name == "string":
        names += ["strchr", "strpbrk", "strstr", "strrchr", "memchr"]
    return "#pragma once\n#include <%s.h>\nnamespace std {\n%s}\n" % (name, "".join("using ::%s;\n" % n for n in names))


def _in_c(text: str) -> str:
    """Declarations as C, one to a line, whichever language reads them."""
    lines = re.sub(r"\s+", " ", text).replace("; ", ";\n")
    return '#ifdef __cplusplus\nextern "C" {\n#endif\n%s\n#ifdef __cplusplus\n}\n#endif\n' % lines


def standard(system: str, cpu: str = "") -> dict[str, str]:
    """The stand-ins every file may need, as they are on this operating system, and on a 32-bit processor."""
    windows = system == "windows"
    headers = {"assert.h": _ASSERT, "inttypes.h": _INTEGERS}
    for name, functions in _FUNCTIONS.items():
        if name == "assert.h":
            continue
        text = "#pragma once\n#include <stddef.h>\n" + _BEFORE[name].replace(
            "PORTSMITH_TIME", "long long" if windows else "long"
        )
        text += '#ifdef __cplusplus\nextern "C" {\n#endif\n' + re.sub(r"\s+", " ", functions).replace("; ", ";\n")
        if name == "stdio.h":
            says = _SAYS.format("path[0] == '/' && path[1] != 0 && path[1] != '/'", UNIX_PATH) + _SAYS.format(
                _TEXT, TEXT_MODE
            )
            text += "\nFILE *fopen(const char *path, const char *mode)%s;\n" % says
        if name == "string.h":
            text += _SEARCHES
        text += "\n#ifdef __cplusplus\n}\n#endif\n"
        if name == "stdio.h":
            text += _RAW.format("fwrite") + _RAW.format("fread")
        headers[name] = text
    if not windows:
        # Not on Windows at all, so it is only here for the computers that have it.
        headers["sys/types.h"] = (
            "#pragma once\n#include <stddef.h>\ntypedef long ssize_t;\ntypedef %s off_t;\ntypedef int pid_t;\n"
            "typedef unsigned int uid_t;\ntypedef unsigned int gid_t;\ntypedef unsigned %s mode_t;\n"
            % (("long long", "short") if system == "macos" else ("long", "int"))
        )
        if cpu == "i686":
            # 32-bit x86 Linux: `ssize_t` is an `int` there, as `size_t` is an `unsigned int`.
            headers["sys/types.h"] = headers["sys/types.h"].replace("typedef long ssize_t;", "typedef int ssize_t;")
        for name, functions in _ALSO_ON_UNIX.items():
            before = "#pragma once\n#include <sys/types.h>\n" + _BEFORE_ON_UNIX.get(name, "")
            headers[name] = headers.get(name, before) + _in_c(functions)
        headers["strings.h"] = "#pragma once\n#include <string.h>\n"
        for name in ("stdio.h", "stdlib.h"):
            headers[name] = headers[name].replace("#include <stddef.h>\n", "#include <sys/types.h>\n", 1)
    headers.update({"c" + name: _wrapper(name) for name in _WRAPPED + _FROM_CLANG})
    headers.update(dict.fromkeys(_CPP, "#pragma once\n#include <%s>\n" % CPP))
    headers[CPP] = stand_in_cpp.TEXT
    return headers


# --- Headers that only some computers have ---------------------------------------------------------------------
# Only ones we are sure about. A header in none of these lists is never reported as missing.
_WINDOWS_ONLY = frozenset(
    """windows.h winsock2.h ws2tcpip.h conio.h direct.h io.h process.h tchar.h share.h crtdbg.h intrin.h
    wincrypt.h bcrypt.h shlwapi.h shlobj.h objbase.h winbase.h windef.h winnt.h excpt.h ntsecapi.h""".split()
)
_NOT_ON_WINDOWS = frozenset(
    """unistd.h strings.h pthread.h dirent.h dlfcn.h poll.h termios.h pwd.h grp.h sched.h semaphore.h syslog.h
    getopt.h glob.h fnmatch.h regex.h libgen.h execinfo.h endian.h byteswap.h alloca.h spawn.h langinfo.h
    ucontext.h wordexp.h aio.h netdb.h arpa/inet.h netinet/in.h netinet/tcp.h net/if.h sys/time.h sys/socket.h
    sys/mman.h sys/ioctl.h sys/wait.h sys/resource.h sys/select.h sys/un.h sys/uio.h sys/param.h sys/file.h
    sys/statvfs.h sys/utsname.h sys/times.h sys/ipc.h sys/shm.h sys/sem.h sys/msg.h features.h""".split()
)
_LINUX_ONLY = frozenset(
    """sys/epoll.h sys/eventfd.h sys/timerfd.h sys/signalfd.h sys/inotify.h sys/prctl.h sys/sendfile.h
    sys/sysinfo.h sys/auxv.h byteswap.h features.h malloc.h""".split()
)
_MAC_ONLY = frozenset(
    "TargetConditionals.h AvailabilityMacros.h libkern/OSByteOrder.h crt_externs.h malloc/malloc.h sys/event.h "
    "sys/sysctl.h".split()
)
_X86_ONLY = frozenset(
    """immintrin.h emmintrin.h xmmintrin.h mmintrin.h pmmintrin.h tmmintrin.h smmintrin.h nmmintrin.h wmmintrin.h
    x86intrin.h cpuid.h""".split()
)
_ARM_ONLY = frozenset("arm_neon.h arm_acle.h arm_sve.h".split())


def missing_on(header: str, system: str, cpu: str) -> bool:
    """True when this computer's standard tools certainly do not have this header."""
    if (header in _X86_ONLY and cpu not in ("x86_64", "i686")) or (header in _ARM_ONLY and cpu != "arm64"):
        return True
    if system == "windows":
        # Microsoft has its own <malloc.h>.
        elsewhere = header in _LINUX_ONLY - {"malloc.h"} or header in _MAC_ONLY or header in _NOT_ON_WINDOWS
        return elsewhere or header.startswith(("linux/", "asm/", "mach/", "CoreFoundation/"))
    if header in _WINDOWS_ONLY:
        return True
    if system == "linux":
        return header in _MAC_ONLY or header.startswith(("mach/", "CoreFoundation/"))
    return header in _LINUX_ONLY or header.startswith(("linux/", "asm/"))


def stand_ins(asked: Iterable[str], system: str, cpu: str, ours: Iterable[str] = ()) -> dict[str, str]:
    """Every stand-in for one computer: the standard ones, and one for each other system header a project asks for.

    `ours` are names that the project's own files have too. One of those never says that it is missing.
    """
    own = set(ours)
    headers = standard(system, cpu)
    for name in asked:
        if name in headers or len(name) > 100 or not re.fullmatch(r"[A-Za-z0-9_]+(?:[/.+-][A-Za-z0-9_]+)*", name):
            continue
        if missing_on(name, system, cpu) and name not in own:
            headers[name] = "#warning %s %s\n" % (NOT_HERE, name)
        elif name in _X86_ONLY | _ARM_ONLY | FROM_CLANG:
            continue  # Clang has its own
        else:
            # It is there. A C++ header has the library's names, and of the others we know nothing more.
            headers[name] = "#pragma once\n#include <%s>\n" % ("stddef.h" if "." in name else CPP)
    return headers


FROM_CLANG = frozenset(
    "stdint.h stddef.h limits.h float.h stdarg.h stdalign.h stdatomic.h stdbool.h stdnoreturn.h iso646.h tgmath.h stdckdint.h unwind.h".split()
)

# --- Functions that only some computers have --------------------------------------------------------------------
# From headers with the same name on both, so a missing header does not give them away. Reported only when
# reading as that computer finds no declaration, so a project that writes its own is never reported.
# Microsoft still has some older names, such as fileno and strdup, so those are not in the list.
_POSIX = frozenset(
    """popen pclose getline getdelim asprintf vasprintf fseeko ftello localtime_r gmtime_r strtok_r
    rand_r setenv unsetenv mkstemp mkdtemp realpath drand48 srand48 strndup stpcpy stpncpy strsep
    strcasecmp strncasecmp strcasestr memmem posix_memalign aligned_alloc nanosleep clock_gettime timegm usleep
    open_memstream fmemopen dprintf flockfile funlockfile""".split()
)
_MICROSOFT = frozenset(
    """strcpy_s strncpy_s strcat_s strncat_s sprintf_s snprintf_s vsnprintf_s _snprintf_s fopen_s freopen_s
    sscanf_s scanf_s fscanf_s memcpy_s memmove_s strtok_s localtime_s gmtime_s _snprintf _vsnprintf _stricmp
    _strnicmp stricmp strnicmp _strdup _itoa _ultoa _i64toa _aligned_malloc _aligned_free _fseeki64 _ftelli64
    _popen _pclose _fileno _fdopen _putenv_s getenv_s _splitpath _splitpath_s _fullpath _wfopen _mkgmtime
    _byteswap_ushort _byteswap_ulong _byteswap_uint64 _rotl _rotr _rotl64 _rotr64 _BitScanForward
    _BitScanReverse _BitScanForward64 _BitScanReverse64 __cpuid __cpuidex""".split()
)
_GNU = frozenset("memrchr strchrnul secure_getenv pipe2 getrandom canonicalize_file_name fopencookie".split())
_APPLE = frozenset("mach_absolute_time getprogname strnstr malloc_size fgetln reallocf arc4random_uniform".split())


def no_such_function(name: str, system: str) -> bool:
    """True when this system's standard library certainly does not have this function."""
    if system == "windows":
        return name in _POSIX or name in _GNU or name in _APPLE
    return name in _MICROSOFT or name in (_GNU if system == "macos" else _APPLE - {"arc4random_uniform"})
