#include <CoreFoundation/CoreFoundation.h>
#include <mach-o/dyld.h>
#include <limits.h>
#include <stdbool.h>
#include <stdio.h>
#include <string.h>
#include <sys/sysctl.h>
#include <sysexits.h>
#include <unistd.h>

#ifndef PORTSMITH_ALERT_TIMEOUT
#define PORTSMITH_ALERT_TIMEOUT 0
#endif

static bool has_apple_silicon(void)
{
    int arm = 0;
    size_t length = sizeof arm;
    return sysctlbyname("hw.optional.arm64", &arm, &length, NULL, 0) == 0 && arm == 1;
}

static int report(const char *message, bool alert, int result)
{
    fprintf(stderr, "%s\n", message);
    if (alert) {
        CFStringRef detail = CFStringCreateWithCString(NULL, message, kCFStringEncodingUTF8);
        CFOptionFlags response;
        int code = CFUserNotificationDisplayAlert(
            PORTSMITH_ALERT_TIMEOUT, kCFUserNotificationStopAlertLevel, NULL, NULL, NULL,
            CFSTR("Portsmith"), detail, CFSTR("OK"), NULL, NULL, &response);
        CFRelease(detail);
        if (code != 0)
            fprintf(stderr, "macOS could not display the Portsmith alert (%d).\n", code);
    }
    return result;
}

int main(int argc, char **argv)
{
    bool check = argc == 2 && strcmp(argv[1], "--check-architecture") == 0;
    bool arm = has_apple_silicon();
    if (arm != PORTSMITH_NEEDS_ARM)
        return report(arm ? "Download the Apple silicon version of Portsmith for this Mac."
                          : "Download the Intel version of Portsmith for this Mac.", !check, EX_CONFIG);
    if (check)
        return 0;

    char runtime[PATH_MAX];
    uint32_t length = sizeof runtime;
    if (_NSGetExecutablePath(runtime, &length) == 0) {
        char *filename = strrchr(runtime, '/');
        if (filename) {
            filename++;
            size_t space = sizeof runtime - (size_t)(filename - runtime);
            if (strlcpy(filename, "Portsmith-runtime", space) < space) {
                argv[0] = runtime;
                execv(runtime, argv);
            }
        }
    }
    return report("Unzip a fresh copy of Portsmith to try opening it again.", true, EX_UNAVAILABLE);
}
