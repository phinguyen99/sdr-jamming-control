/* syscalls.c - stub newlib-nano (khong co he dieu hanh/file). Giu cho build sach canh bao cua nosys.specs. */
#include <errno.h>
#include <sys/stat.h>
#include <sys/types.h>
#undef errno
extern int errno;

int _close(int fd)                  { (void)fd; errno = EBADF; return -1; }
int _fstat(int fd, struct stat *st) { (void)fd; st->st_mode = S_IFCHR; return 0; }
int _isatty(int fd)                 { (void)fd; return 1; }
int _lseek(int fd, int off, int wh) { (void)fd; (void)off; (void)wh; return 0; }
int _read(int fd, char *p, int n)   { (void)fd; (void)p; (void)n; return 0; }
int _write(int fd, char *p, int n)  { (void)fd; (void)p; return n; }
int _getpid(void)                   { return 1; }
int _kill(int pid, int sig)         { (void)pid; (void)sig; errno = EINVAL; return -1; }
