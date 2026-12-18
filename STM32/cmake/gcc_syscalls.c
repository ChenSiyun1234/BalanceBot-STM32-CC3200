#include <errno.h>
#include <stddef.h>
#include <stdio.h>
#include <sys/stat.h>
#include <unistd.h>

extern char _heap_start, _heap_end;

void *_sbrk(ptrdiff_t increment)
{
    static char *current = &_heap_start;
    char *previous = current;

    if (increment > &_heap_end - current || increment < &_heap_start - current) {
        errno = ENOMEM;
        return (void *)-1;
    }
    current += increment;
    return previous;
}

int _write(int fd, const char *buf, int len)
{
    if (fd != STDOUT_FILENO && fd != STDERR_FILENO) {
        errno = EBADF;
        return -1;
    }
    for (int i = 0; i < len; ++i)
        fputc((unsigned char)buf[i], stdout);
    return len;
}

int _read(int fd, char *buf, int len)
{
    if (fd != STDIN_FILENO) {
        errno = EBADF;
        return -1;
    }
    for (int i = 0; i < len; ++i)
        buf[i] = (char)fgetc(stdin);
    return len;
}

int _fstat(int fd, struct stat *st)
{
    if (fd < STDIN_FILENO || fd > STDERR_FILENO) {
        errno = EBADF;
        return -1;
    }
    st->st_mode = S_IFCHR;
    return 0;
}

int _isatty(int fd)
{
    return fd >= STDIN_FILENO && fd <= STDERR_FILENO;
}

int _close(int fd)
{
    (void)fd;
    errno = EBADF;
    return -1;
}

off_t _lseek(int fd, off_t offset, int whence)
{
    (void)fd;
    (void)offset;
    (void)whence;
    errno = ESPIPE;
    return -1;
}

int _getpid(void)
{
    return 1;
}

int _kill(int pid, int sig)
{
    (void)pid;
    (void)sig;
    errno = EINVAL;
    return -1;
}

void _exit(int status)
{
    (void)status;
    while (1) {}
}
