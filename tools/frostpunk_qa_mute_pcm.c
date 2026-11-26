#include <OpenAL/al.h>
#include <stddef.h>
#include <stdatomic.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>

static void mute_buffer(ALuint buffer, ALenum format, const ALvoid *audio,
                        ALsizei size, ALsizei rate) {
    static atomic_flag reported = ATOMIC_FLAG_INIT;
    if (size <= 0 || audio == NULL) {
        alBufferData(buffer, format, audio, size, rate);
        return;
    }

    int value;
    switch (format) {
        case AL_FORMAT_MONO8:
        case AL_FORMAT_STEREO8:
            value = 128;
            break;
        case AL_FORMAT_MONO16:
        case AL_FORMAT_STEREO16:
        case 0x10010: /* AL_FORMAT_MONO_FLOAT32 */
        case 0x10011: /* AL_FORMAT_STEREO_FLOAT32 */
            value = 0;
            break;
        default: {
            static const char unsupported[] = "[Frostpunk QA] Unsupported OpenAL buffer format. Stopping before playback.\n";
            (void)write(STDERR_FILENO, unsupported, sizeof(unsupported) - 1);
            _exit(74);
        }
    }

    void *silence = malloc((size_t)size);
    if (!silence)
        _exit(74);
    memset(silence, value, (size_t)size);
    alBufferData(buffer, format, silence, size, rate);
    free(silence);

    if (!atomic_flag_test_and_set(&reported)) {
        static const char receipt[] = "[Frostpunk QA] OpenAL PCM replaced with silence; playback timing preserved\n";
        (void)write(STDERR_FILENO, receipt, sizeof(receipt) - 1);
    }
}

#ifndef QA_BUFFER_TEST
__attribute__((used, section("__DATA,__interpose")))
static const struct { const void *replacement, *original; } symbols[] = {
    { (const void *)mute_buffer, (const void *)alBufferData },
};
#endif
