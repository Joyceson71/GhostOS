#include "vga.h"
#include "hal.h"
#include "pci.h"
#define W 80u
#define H 25u
static volatile uint16_t *const cells=(volatile uint16_t *)0xb8000;
static unsigned row,col,enabled;
static uint8_t reg(uint16_t index,uint16_t data,uint8_t n){
    hal_out8(index,n);return hal_in8(data);
}
static void cursor(void){
    unsigned pos=row*W+col;
    hal_out8(0x3d4,14);hal_out8(0x3d5,(uint8_t)(pos>>8));
    hal_out8(0x3d4,15);hal_out8(0x3d5,(uint8_t)pos);
}
int vga_ready(void){return enabled!=0;}
int vga_init(void){
    /* Only use a firmware-configured color VGA text aperture. No mode switch. */
    if(!pci_has_vga()||!(hal_in8(0x3cc)&1))return 0;
    uint8_t gc=reg(0x3ce,0x3cf,6);
    if((gc&0x0d)!=0x0c||reg(0x3d4,0x3d5,1)!=79)return 0;
    if(reg(0x3d4,0x3d5,12)||reg(0x3d4,0x3d5,13))return 0;
    for(unsigned i=0;i<W*H;i++)cells[i]=0x0720;
    enabled=1;cursor();return 1;
}
void vga_byte(uint8_t c){
    if(!enabled)return;
    if(c=='\r')col=0;
    else if(c=='\n'){col=0;row++;}
    else if(c==8){if(col)col--;}
    else if(c>=32&&c<=126){
        cells[row*W+col]=(uint16_t)(0x0700|c);
        if(++col==W){col=0;row++;}
    }
    if(row==H){
        for(unsigned i=0;i<W*(H-1);i++)cells[i]=cells[i+W];
        for(unsigned i=W*(H-1);i<W*H;i++)cells[i]=0x0720;
        row=H-1;
    }
    cursor();
}
