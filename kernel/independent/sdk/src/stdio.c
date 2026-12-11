#include <stdio.h>
#include <ghost.h>
#include <unistd.h>
#include <errno.h>
#include <string.h>
#include <stdarg.h>
struct ghost_file {int fd;unsigned used,mode,len,error,eof;unsigned char buf[64];};
static FILE streams[4],console={.fd=-1,.used=1,.mode=2};
FILE *stdout=&console,*stderr=&console;
int fflush(FILE *f){
    if(!f){int r=fflush(stdout);for(unsigned i=0;i<4;i++)if(streams[i].used&&fflush(&streams[i])<0)r=-1;return r;}
    if(!f->used){errno=EBADF;return -1;}
    if(!f->len)return 0;
    long r=f->fd<0?ghost_syscall(21,(uintptr_t)f->buf,f->len,0):write(f->fd,f->buf,f->len);
    if(r!=(long)f->len){if(f->fd<0&&r<0)errno=(int)-r;f->error=1;return -1;}
    f->len=0;return 0;
}
int __ghost_stdio_exit(void){return fflush(0);}
FILE *fopen(const char *p,const char *mode){
    unsigned flags=0;if(!strcmp(mode,"r"))flags=1;else if(!strcmp(mode,"w"))flags=2;else if(!strcmp(mode,"r+"))flags=3;else if(!strcmp(mode,"w+"))flags=3;else{errno=EINVAL;return 0;}
    unsigned i=0;while(i<4&&streams[i].used)i++;if(i==4){errno=EMFILE;return 0;}
    int fd=open(p,flags);
    if(mode[0]=='w'){
        if(fd<0&&errno==ENOENT)fd=open(p,flags|4);
        if(fd>=0){long r=ghost_syscall(29,fd,0,0);if(r<0){close(fd);errno=(int)-r;return 0;}}
    }
    if(fd<0)return 0;
    streams[i]=(FILE){.fd=fd,.used=1,.mode=flags};return &streams[i];
}
int fclose(FILE *f){if(!f||!f->used||f->fd<0){errno=EBADF;return -1;}int r=fflush(f);if(close(f->fd)<0)r=-1;f->used=0;return r;}
size_t fwrite(const void *p,size_t s,size_t n,FILE *f){
    if(!s||!n)return 0;
    if(!f||!f->used||!(f->mode&2)||n>SIZE_MAX/s){errno=EINVAL;return 0;}
    size_t i=0,total=s*n;const unsigned char *v=p;
    while(i<total){
        if(f->len==sizeof f->buf&&fflush(f)<0)break;
        f->buf[f->len++]=v[i++];
    }
    return i/s;
}
size_t fread(void *p,size_t s,size_t n,FILE *f){
    if(!s||!n)return 0;
    if(!f||!f->used||!(f->mode&1)||n>SIZE_MAX/s){errno=EINVAL;return 0;}
    if(fflush(f)<0)return 0;
    size_t i=0,total=s*n;
    while(i<total){long r=read(f->fd,(char *)p+i,total-i);if(r<=0){if(r<0)f->error=1;else f->eof=1;break;}i+=(size_t)r;}
    return i/s;
}
int fseek(FILE *f,long off,int whence){if(!f||!f->used||f->fd<0){errno=EBADF;return -1;}if(fflush(f)<0||lseek(f->fd,off,whence)<0)return -1;f->eof=0;return 0;}
int ferror(FILE *f){return f->error!=0;}
int feof(FILE *f){return f->eof!=0;}
int fputc(int c,FILE *f){unsigned char v=(unsigned char)c;return fwrite(&v,1,1,f)==1?v:EOF;}
int fputs(const char *s,FILE *f){size_t n=strlen(s);return fwrite(s,1,n,f)==n?0:EOF;}
int puts(const char *s){return fputs(s,stdout)<0||fputc('\n',stdout)<0?EOF:0;}
int putchar(int c){return fputc(c,stdout);}
static int format(FILE *f,const char *s,va_list ap){
    int count=0;
    while(*s){
        if(*s!='%'){if(fputc(*s++,f)<0)return -1;count++;continue;}
        char c=*++s;if(!c)return -1;s++;
        if(c=='s'){const char *p=va_arg(ap,const char *);if(!p)p="(null)";if(fputs(p,f)<0)return -1;count+=(int)strlen(p);continue;}
        if(c=='c'||c=='%'){if(fputc(c=='c'?va_arg(ap,int):'%',f)<0)return -1;count++;continue;}
        unsigned base=c=='x'?16:10,v;
        if(c=='d'){int x=va_arg(ap,int);v=(unsigned)x;if(x<0){if(fputc('-',f)<0)return -1;count++;v=0u-v;}}
        else if(c=='u'||c=='x')v=va_arg(ap,unsigned);
        else{errno=EINVAL;return -1;}
        char buf[16];unsigned n=0;do{buf[n++]="0123456789abcdef"[v%base];v/=base;}while(v);
        count+=(int)n;while(n)if(fputc(buf[--n],f)<0)return -1;
    }
    return count;
}
int printf(const char *fmt,...){va_list ap;va_start(ap,fmt);int r=format(stdout,fmt,ap);va_end(ap);return r;}
int fprintf(FILE *f,const char *fmt,...){va_list ap;va_start(ap,fmt);int r=format(f,fmt,ap);va_end(ap);return r;}
