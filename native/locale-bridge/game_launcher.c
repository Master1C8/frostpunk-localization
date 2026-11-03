/* Execute a signing-only derivative; preserve the original bytes as a resource. Every normal
 * game entry point starts this loader, including Finder and GOG's original path. */
#include <mach-o/dyld.h>
#include <CoreFoundation/CoreFoundation.h>
#include <libgen.h>
#include <limits.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>

static int fail(const char *detail) {
    fprintf(stderr,"Frostpunk VN: %s\n",detail);
    CFUserNotificationDisplayAlert(0,kCFUserNotificationStopAlertLevel,0,0,0,
        CFSTR("Frostpunk VN"),CFSTR("The VN language loader could not start the game. Reinstall the localization package or restore its backup."),
        CFSTR("OK"),0,0,0);
    return 78;
}

int main(int argc,char **argv) {
    char path[PATH_MAX],resolved[PATH_MAX],original[PATH_MAX],library[PATH_MAX],resources[PATH_MAX],config[PATH_MAX],canonicalLibrary[PATH_MAX];
    uint32_t size=sizeof(path);
    if (_NSGetExecutablePath(path,&size) || !realpath(path,resolved)) return fail("Cannot locate the game");
    char *folder=dirname(resolved);
    if (snprintf(original,sizeof(original),"%s/Frostpunk.vn-engine",folder)>=(int)sizeof(original) ||
        snprintf(library,sizeof(library),"%s/../Frameworks/VNFrostpunkLanguages.dylib",folder)>=(int)sizeof(library) ||
        snprintf(config,sizeof(config),"%s/../Resources/VNLocalizations/locales.json",folder)>=(int)sizeof(config) ||
        snprintf(resources,sizeof(resources),"%s/../Resources",folder)>=(int)sizeof(resources))
        return fail("Game path is too long");
    if (access(original,X_OK) || access(library,R_OK) || access(config,R_OK) || !realpath(library,canonicalLibrary))
        return fail("Missing original game or language bridge");
    const char *previous=getenv("DYLD_INSERT_LIBRARIES");
    size_t length=strlen(canonicalLibrary)+(previous?strlen(previous)+1:0)+1;
    char *injected=malloc(length);if (!injected) return fail("Not enough memory");
    snprintf(injected,length,"%s%s%s",canonicalLibrary,previous&&*previous?":":"",previous?previous:"");
    if (setenv("DYLD_INSERT_LIBRARIES",injected,1) || setenv("VN_FROSTPUNK_LOCALES",config,1) || chdir(resources))
        return fail("Cannot prepare the game environment");
    /* argv[0] retains the original launch name; the original bytes are executed. */
    execv(original,argv);
    (void)argc;
    return fail("Cannot execute the original game");
}
