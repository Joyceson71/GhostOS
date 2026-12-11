#ifndef GHOST_AUDIO_H
#define GHOST_AUDIO_H
#include <stdint.h>
struct pcm {const uint8_t *data;unsigned bytes,rate,channels;};
int wav_parse(const uint8_t *,unsigned,struct pcm *);
int audio_test(void);
int audio_init(void);
int audio_play(const struct pcm *);
int audio_tone(void);
void audio_status(void);
int audio_volume(unsigned);
int hda_init(void);
int hda_play(const int16_t *,unsigned,unsigned);
void hda_status(void);
#endif
