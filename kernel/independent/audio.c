#include "audio.h"
#include "console.h"
#define FRAMES 16384u
static int16_t pcm_buffer[FRAMES*2];
static unsigned volume=50,played;
static unsigned le16(const uint8_t *p){return p[0]|((unsigned)p[1]<<8);}
static uint32_t le32(const uint8_t *p){return le16(p)|((uint32_t)le16(p+2)<<16);}
static int id(const uint8_t *p,const char *s){return p[0]==s[0]&&p[1]==s[1]&&p[2]==s[2]&&p[3]==s[3];}
int wav_parse(const uint8_t *p,unsigned n,struct pcm *out){
    if(n<12||!id(p,"RIFF")||!id(p+8,"WAVE")||le32(p+4)!=n-8)return 0;
    struct pcm a={0};unsigned fmt=0,data=0;
    for(unsigned i=12;i<n;){
        if(n-i<8)return 0;
        uint32_t len=le32(p+i+4);
        if(len>n-i-8)return 0;
        const uint8_t *b=p+i+8;
        if(id(p+i,"fmt ")){
            if(fmt++||len!=16||le16(b)!=1||le16(b+14)!=16)return 0;
            a.channels=le16(b+2);a.rate=le32(b+4);
            if((a.channels!=1&&a.channels!=2)||(a.rate!=48000&&a.rate!=44100)||
               le16(b+12)!=a.channels*2||le32(b+8)!=a.rate*a.channels*2)return 0;
        }else if(id(p+i,"data")){
            if(data++||!len)return 0;
            a.data=b;a.bytes=len;
        }
        if((len&1)&&len==n-i-8)return 0;
        i+=8+len+(len&1);
    }
    if(fmt!=1||data!=1||a.bytes%(a.channels*2)||a.bytes/(a.channels*2)>FRAMES)return 0;
    *out=a;return 1;
}
int audio_init(void){return hda_init();}
int audio_volume(unsigned n){if(n>100)return -22;volume=n;return 0;}
int audio_play(const struct pcm *p){
    if(!p||!p->data||(p->channels!=1&&p->channels!=2)||(p->rate!=48000&&p->rate!=44100)||
       !p->bytes||p->bytes%(p->channels*2))return -22;
    unsigned frames=p->bytes/(p->channels*2);
    if(frames>FRAMES)return -27;
    for(unsigned i=0;i<frames;i++){
        int32_t l=(int16_t)le16(p->data+i*p->channels*2);
        int32_t r=p->channels==2?(int16_t)le16(p->data+i*4+2):l;
        pcm_buffer[i*2]=(int16_t)(l*(int)volume/100);
        pcm_buffer[i*2+1]=(int16_t)(r*(int)volume/100);
    }
    int rc=hda_play(pcm_buffer,frames,p->rate);if(!rc)played++;return rc;
}
int audio_tone(void){
    /* Low-amplitude 440 Hz triangle wave, 250 ms, no floating point. */
    unsigned phase=0;
    for(unsigned i=0;i<12000;i++){
        int32_t v=phase<24000?(int32_t)phase-12000:36000-(int32_t)phase;
        v=v*(int)volume/400;
        pcm_buffer[i*2]=pcm_buffer[i*2+1]=(int16_t)v;
        phase+=440;if(phase>=48000)phase-=48000;
    }
    int rc=hda_play(pcm_buffer,12000,48000);if(!rc)played++;return rc;
}
void audio_status(void){
    hda_status();serial("Volume: ");console_number(volume);serial("%\r\nAudio plays: ");console_number(played);serial("\r\n");
}
int audio_test(void){
    uint8_t b[48]={'R','I','F','F',40,0,0,0,'W','A','V','E','f','m','t',' ',16,0,0,0,1,0,1,0,
        0x80,0xbb,0,0,0,0x77,1,0,2,0,16,0,'d','a','t','a',4,0,0,0,0,0,0xff,0x7f};
    struct pcm p;
    if(!wav_parse(b,sizeof b,&p)||p.rate!=48000||p.channels!=1||p.bytes!=4)return 0;
    b[34]=8;if(wav_parse(b,sizeof b,&p))return 0;b[34]=16;
    b[40]=5;if(wav_parse(b,sizeof b,&p))return 0;b[40]=4;
    b[4]=39;if(wav_parse(b,sizeof b,&p))return 0;
    return audio_volume(101)==-22&&volume==50;
}
