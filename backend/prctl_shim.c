/* Postgres calls prctl(PR_SET_PDEATHSIG) while starting. Vercel's Python
 * sandbox returns EPERM for that, and Postgres treats it as fatal. This
 * library pretends that one call succeeded and forwards every other prctl. */
#define _GNU_SOURCE
#include <dlfcn.h>
#include <stdarg.h>
#include <sys/prctl.h>

int prctl(int option, ...) {
    unsigned long args[4] = {0, 0, 0, 0};
    va_list ap;
    va_start(ap, option);
    for (int i = 0; i < 4; i++) {
        args[i] = va_arg(ap, unsigned long);
    }
    va_end(ap);
    if (option == PR_SET_PDEATHSIG) {
        return 0;
    }
    static int (*real_prctl)(int, unsigned long, unsigned long, unsigned long, unsigned long) = 0;
    if (!real_prctl) {
        real_prctl = dlsym(RTLD_NEXT, "prctl");
    }
    return real_prctl(option, args[0], args[1], args[2], args[3]);
}
