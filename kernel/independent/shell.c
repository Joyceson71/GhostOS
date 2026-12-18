#include "shell.h"
#include "console.h"
#include "timer.h"
#include "process.h"
#include "vfs.h"
#include "ramfs.h"
#include "memory.h"
#include "user.h"
#include "block.h"
#include "diskfs.h"
#include "keyboard.h"
#include "vga.h"
#include "pci.h"
#include "iommu.h"
#include "graphics.h"
#include "mouse.h"
#include "net.h"
#include "usb.h"
#include "scsi.h"
#include "fat32.h"
#include "audio.h"
#include "storage.h"
#include "acpi.h"
#include "smp.h"
#include "mp_sched.h"
#include "sdk/include/ghost_start.h"
static uint8_t file_buffer[RAMFS_FILE_MAX];
extern const uint8_t shell_elf_start[],shell_elf_end[],gui_elf_start[],gui_elf_end[];
extern const uint8_t desktop_elf_start[],desktop_elf_end[],files_elf_start[],files_elf_end[],editor_elf_start[],editor_elf_end[];
static unsigned after_cr;
static int equal(const char *a,const char *b){
    while(*a&&*a==*b){a++;b++;}
    return *a==*b;
}
static char *word(char **cursor){
    char *p=*cursor;
    while(*p==' ')p++;
    char *start=p;
    while(*p&&*p!=' ')p++;
    if(*p)*p++=0;
    *cursor=p;return start;
}
static char *rest(char *p){while(*p==' ')p++;return p;}
static unsigned length(const char *p){unsigned n=0;while(p[n])n++;return n;}
static void error(int rc){serial("error -");console_number((uint64_t)(-(int64_t)rc));serial("\r\n");}
static void status(int rc){if(rc<0)error(rc);else serial("ok\r\n");}
static int line_read(char line[128]){
    unsigned n=0,overflow=0;
    for(;;){
        uint8_t c=console_get();
        if(after_cr){after_cr=0;if(c=='\n')continue;}
        if(c=='\r'||c=='\n'){
            after_cr=c=='\r';serial("\r\n");line[n]=0;
            return !overflow;
        }
        if(c==3){serial("^C\r\n");line[0]=0;return 1;}
        if(c==8||c==127){
            if(n&&!overflow){n--;serial("\b \b");}
            continue;
        }
        if(c<32||c>126)continue;
        if(n==127){overflow=1;continue;}
        line[n++]=(char)c;console_byte(c);
    }
}
static int decimal(const char *s,uint64_t *n){
    *n=0;
    while(*s){
        if(*s<'0'||*s>'9'||*n>(UINT64_MAX-(unsigned)(*s-'0'))/10)return 0;
        *n=*n*10+(unsigned)(*s++-'0');
    }
    return 1;
}
static void run(const char *path,uint64_t arg,int network){
    int n=vfs_kread(path,file_buffer,sizeof file_buffer);
    if(n<0){error(n);return;}
    unsigned before=physical_available();
    unsigned pid=process_spawn_elf(file_buffer,(size_t)n);
    if(!pid){serial("error: invalid ELF or process limit\r\n");return;}
    if(network&&!process_net_allow(pid,(unsigned)network))user_test_fault();
    int result=process_foreground(pid,arg);
    const struct process *p=process_lookup(pid);
    if(!result||!p)user_test_fault();
    if(result==2)serial("process timeout\r\n");
    else if(p->state==PROCESS_FAULTED){serial("process fault vector ");console_number(p->fault_vector);serial("\r\n");}
    else {serial("exit ");console_number(p->status);serial("\r\n");}
    if(!process_reap(pid)||physical_available()!=before)user_test_fault();
}
static void provision(const char *path,const uint8_t *start,const uint8_t *end){
    size_t size=(uintptr_t)end-(uintptr_t)start;
    if(size>sizeof file_buffer)user_test_fault();
    int rc=vfs_kcreate(path,start,(unsigned)size);
    if(rc&&rc!=-17)serial("workspace program not provisioned\r\n");
}
static void sdk_run(char *tail){
    struct ghost_startup launch={0};
    char *name=word(&tail);
    unsigned n=length(name);
    if(!n||n>=GHOST_STR_MAX){error(-22);return;}
    for(unsigned i=0;i<=n;i++)launch.argv[0][i]=name[i];
    launch.argc=1;
    while(*rest(tail)){
        char *v=word(&tail);n=length(v);
        if(n>=GHOST_STR_MAX){error(-22);return;}
        unsigned env=0;for(unsigned j=0;j<n;j++)if(v[j]=='=')env=1;
        char *dst;
        if(env){if(launch.envc==GHOST_ENV_MAX){error(-22);return;}dst=launch.env[launch.envc++];}
        else{if(launch.argc==GHOST_ARG_MAX){error(-22);return;}dst=launch.argv[launch.argc++];}
        for(unsigned j=0;j<=n;j++)dst[j]=v[j];
    }
    int size=vfs_kread(name,file_buffer,sizeof file_buffer);
    if(size<0)error(size);else status(mp_run_sdk(file_buffer,(unsigned)size,&launch));
}
int shell_run(unsigned root_mode,const uint8_t root_id[16]){
    size_t n=(uintptr_t)shell_elf_end-(uintptr_t)shell_elf_start;
    static const uint8_t welcome[]="GhostOS RAM filesystem\n";
    (void)pci_scan();
    if(!graphics_ready())(void)vga_init();
    (void)keyboard_init();
    if(graphics_ready())(void)mouse_init();
    int storage=root_mode?0:block_init();
    if(root_mode!=3){(void)net_init();(void)usb_init();(void)audio_init();}
    int volume=0;
    if(root_mode==1){storage_scan();volume=diskfs_mount(ST_NVME,root_id);}
    else if(!root_mode&&storage==1)volume=diskfs_mount(ST_VIRTIO,0);
    if(root_mode==3)serial("GhostOS hardware lab: automatic DMA drivers and persistent root disabled\r\n");
    else if(root_mode==2)serial("GhostOS recovery mode: persistent root disabled\r\n");
    else if(root_mode==1)serial(volume?"GhostOS native NVMe root selected\r\n":"GhostOS native root unavailable; RAM recovery only\r\n");
    if(volume!=2&&(n>sizeof file_buffer||vfs_kmkdir("/bin")||vfs_kmkdir("/tmp")||
       vfs_kcreate("/bin/hello",shell_elf_start,(unsigned)n)||
       vfs_kcreate("/README",welcome,sizeof welcome-1)))return 0;
    if(graphics_ready()){
        size_t size=(uintptr_t)gui_elf_end-(uintptr_t)gui_elf_start;
        if(size>sizeof file_buffer)return 0;
        int rc=vfs_kcreate("/bin/gui",gui_elf_start,(unsigned)size);
        if(rc&&rc!=-17)serial("GUI program not provisioned\r\n");
        provision("/bin/desk",desktop_elf_start,desktop_elf_end);
        provision("/bin/files",files_elf_start,files_elf_end);
        provision("/bin/editor",editor_elf_start,editor_elf_end);
    }
    if(storage==1||root_mode==1)serial(volume==2?"GhostFS snapshot restored\r\n":volume==1?"GhostFS prepared volume\r\n":"GhostFS volume not recognized; RAM only\r\n");
    else if(storage<0)serial("VirtIO device unsupported; RAM only\r\n");
    serial("GhostOS native serial shell 0.0.41\r\nType help for commands.\r\n");
    for(;;){
        char line[128];serial("ghost> ");
        if(!line_read(line)){serial("error: line too long\r\n");continue;}
        char *cursor=line,*cmd=word(&cursor);
        if(!*cmd)continue;
        char *path=word(&cursor),*tail=rest(cursor);
        if(equal(cmd,"help")&&!*path)serial("help hw iommu uname pwd mem ls cat mkdir touch write rm run disk sync devices desktop gui workspace net ping udp dhcp dns http socket tcp firewall usb media mount umount fls fcat import audio volume tone play storage gpt sector partread acpi cpus apic smp shutdown reboot halt\r\n");
        else if(equal(cmd,"iommu")&&!*path&&!*tail)iommu_status();
        else if(equal(cmd,"hw")){
            if(!*path&&!*tail){
                pci_inventory();acpi_cpu_power_status();
                serial("Firmware framebuffer dimensions: ");console_number(graphics_width());
                serial("x");console_number(graphics_height());serial("\r\n");
            }
            else if(root_mode==3&&mp_idle()&&equal(tail,"confirm")){
#ifdef GHOST_HW_LAB
                if(equal(path,"nvme"))status(nvme_lab_init(0)==1?0:-19);
                else if(equal(path,"nvme-isolated"))status(nvme_lab_init(1)==1?0:-19);
                else if(equal(path,"dmafault"))status(nvme_dma_fault_test());
                else if(equal(path,"dmamap"))status(nvme_dma_map_test());
                else if(equal(path,"dmaalloc"))status(nvme_dma_alloc_test());
                else if(equal(path,"dmascatter"))status(nvme_dma_scatter_test());
                else if(equal(path,"nvmerecover"))status(nvme_recovery_test());
                else if(equal(path,"usbhalt"))status(usb_halt_test());
                else if(equal(path,"usbfault"))status(usb_dma_fault_test());
                else if(equal(path,"usbdma"))status(usb_dma_alloc_test());
                else if(equal(path,"usb-isolated"))status(usb_lab_isolated()==1?0:-19);
                else if(equal(path,"usb"))status(usb_lab_init(0)==1?0:-19);
                else if(equal(path,"usb1503"))status(usb_lab_init(1503)==1?0:-19);
                else if(equal(path,"usb1504"))status(usb_lab_init(1504)==1?0:-19);
                else if(equal(path,"usb1505"))status(usb_lab_init(1505)==1?0:-19);
                else error(-22);
#else
                error(-95);
#endif
            }else error(-22);
        }
        else if(equal(cmd,"uname")&&!*path)serial("GhostOS 0.0.41 x86_64\r\n");
        else if(equal(cmd,"pwd")&&!*path)serial("/\r\n");
        else if(equal(cmd,"mem")&&!*path){serial("free pages: ");console_number(physical_available());serial("\r\n");}
        else if(equal(cmd,"devices")&&!*path){
            serial("PCI functions: ");console_number(pci_count());
            serial("\r\nPCI drivers bound: ");console_number(pci_bound_count());
            serial(keyboard_ready()?"\r\nPS/2 keyboard: IRQ1\r\n":"\r\nPS/2 keyboard: unavailable\r\n");
            serial("keyboard IRQs: ");console_number(keyboard_irqs());
            serial("\r\nkeyboard drops: ");console_number(keyboard_drops());
            serial(graphics_ready()?"\r\nFramebuffer: active\r\n":"\r\nFramebuffer: unavailable\r\n");
            serial(mouse_ready()?"PS/2 mouse: IRQ12\r\n":"PS/2 mouse: unavailable\r\n");
            serial("mouse IRQs: ");console_number(mouse_irqs());serial("\r\nmouse event drops: ");console_number(mouse_event_drops());serial("\r\n");
            serial(vga_ready()?"\r\nVGA text: active\r\n":"\r\nVGA text: unavailable\r\n");
        }
        else if(equal(cmd,"desktop")&&!*path){if(!graphics_desktop())serial("error: framebuffer unavailable\r\n");}
        else if(equal(cmd,"gui")&&!*path){
            if(!graphics_ready())serial("error: framebuffer unavailable\r\n");
            else{
                int n=vfs_kread("/bin/gui",file_buffer,sizeof file_buffer);
                if(n<0)error(n);
                else if(!graphics_apps(file_buffer,(size_t)n))serial("error: GUI launch failed\r\n");
            }
        }
        else if(equal(cmd,"workspace")&&!*path){
            if(!graphics_ready())serial("error: framebuffer unavailable\r\n");
            else{
                int n=vfs_kread("/bin/desk",file_buffer,sizeof file_buffer);
                if(n<0)error(n);
                else if(!graphics_workspace(file_buffer,(size_t)n))serial("error: workspace launch failed\r\n");
            }
        }
        else if(equal(cmd,"net")&&!*path)net_status();
        else if(equal(cmd,"ping")&&!*path)net_ping();
        else if(equal(cmd,"udp")&&*path&&!*tail)net_udp(path);
        else if(equal(cmd,"dhcp")&&!*path)net_dhcp();
        else if(equal(cmd,"dns")&&!*path)net_dns();
        else if(equal(cmd,"http")&&!*path)net_http();
        else if(equal(cmd,"socket")&&!*path)run("/bin/hello",3,1);
        else if(equal(cmd,"tcp")&&!*tail){
            if(!*path)run("/bin/hello",5,2);
            else if(equal(path,"fault"))run("/bin/hello",6,2);
            else if(equal(path,"timeout"))run("/bin/hello",7,2);
            else serial("error: tcp option\r\n");
        }
        else if(equal(cmd,"firewall")&&!*tail){
            if(!*path)net_firewall(2);
            else if(equal(path,"echo-on"))net_firewall(1);
            else if(equal(path,"echo-off"))net_firewall(0);
            else serial("error: firewall option\r\n");
        }
        else if(equal(cmd,"usb")&&!*path)usb_status();
        else if(equal(cmd,"media")&&!*path){
            usb_poll();serial("USB sectors: ");console_number(scsi_capacity());
            serial(fat_mounted()?"\r\nFAT32: mounted read-only\r\n":"\r\nFAT32: unmounted\r\n");
        }
        else if(equal(cmd,"mount")&&!*path){usb_poll();status(fat_mount());}
        else if(equal(cmd,"umount")&&!*path){fat_unmount();status(0);}
        else if(equal(cmd,"fls")&&!*tail){
            usb_poll();unsigned pos=0;struct vfs_dirent e;int rc;
            /* Bound shell output and repeated directory scans. */
            while(pos<128&&(rc=fat_list(*path?path:"/",&pos,&e))==1){
                serial(e.type==VFS_DIR?"d ":"f ");serial(e.name);serial("\r\n");
            }
            if(pos==128)serial("listing limit\r\n");
            else if(rc<0)error(rc);
        }
        else if(equal(cmd,"fcat")&&*path&&!*tail){
            usb_poll();int rc=fat_read(path,file_buffer,sizeof file_buffer);
            if(rc<0)error(rc);else{console_text(file_buffer,(size_t)rc);if(!rc||file_buffer[rc-1]!='\n')serial("\r\n");}
        }
        else if(equal(cmd,"import")&&*path&&*tail){
            usb_poll();int rc=fat_read(path,file_buffer,sizeof file_buffer);
            if(rc<0)error(rc);else status(vfs_kcreate(tail,file_buffer,(unsigned)rc));
        }
        else if(equal(cmd,"audio")&&!*path)audio_status();
        else if(equal(cmd,"volume")&&*path&&!*tail){
            uint64_t value;if(!decimal(path,&value)||value>100)error(-22);else status(audio_volume((unsigned)value));
        }
        else if(equal(cmd,"tone")&&!*path)status(audio_tone());
        else if(equal(cmd,"play")&&*path&&!*tail){
            int rc=vfs_kread(path,file_buffer,sizeof file_buffer);struct pcm pcm;
            if(rc<0)error(rc);
            else if(!wav_parse(file_buffer,(unsigned)rc,&pcm))error(-22);
            else status(audio_play(&pcm));
        }
        else if(equal(cmd,"storage")&&!*tail){
            if(!*path)storage_status();
            else if(equal(path,"scan")&&root_mode!=3){storage_scan();storage_status();}
            else error(-22);
        }
        else if(equal(cmd,"gpt")&&*path&&!*tail){
            int id=storage_find(path);if(id<0)error(-22);else status(gpt_list((unsigned)id));
        }
        else if(equal(cmd,"sector")&&*path&&*tail){
            int id=storage_find(path);uint64_t lba;
            if(id<0||!decimal(tail,&lba))error(-22);else status(storage_sector((unsigned)id,lba));
        }
        else if(equal(cmd,"partread")&&*path&&*tail){
            char *number=word(&tail);tail=rest(tail);
            int id=storage_find(path);uint64_t part,lba;
            if(id<0||!decimal(number,&part)||part>128||!*tail||!decimal(tail,&lba))error(-22);
            else status(gpt_sector((unsigned)id,(unsigned)part,lba));
        }
        else if(equal(cmd,"disk")&&!*path){
            serial("PCI functions: ");console_number(block_pci_count());
            serial("\r\nblock sectors: ");console_number(block_capacity());
            serial("\r\nGhostFS generation: ");console_number(diskfs_generation());
            serial(diskfs_state()?(diskfs_writable()?" rw\r\n":" ro\r\n"):" unavailable\r\n");
            serial("GhostFS backend: ");serial(diskfs_backend());serial("\r\n");
        }else if(equal(cmd,"sync")&&!*path){
            if(diskfs_sync()){serial("saved generation ");console_number(diskfs_generation());serial("\r\n");}
            else serial("error: volume unavailable or sync failed\r\n");
        }
        else if(equal(cmd,"clock")&&!*path){
            serial("BSP invariant TSC Hz: ");console_number(timer_clock_hz());
            serial("\r\nBSP monotonic ns: ");console_number(timer_clock_ns());
            serial("\r\n");
            if(!timer_clock_hz())serial("Continuous clock unavailable\r\n");
        }
        else if(equal(cmd,"acpi")&&equal(path,"route")){
            unsigned sid=0,n=0,valid=1;
            for(const char *p=tail;*p;p++){
                if(*p<'0'||*p>'9'||n++>=5){valid=0;break;}
                sid=sid*10+(unsigned)(*p-'0');
            }
            if(!valid||!n||sid>65535)error(-22);
            else acpi_ivrs_route_status(sid);
        }
        else if(equal(cmd,"acpi")&&!*path)acpi_status();
        else if(equal(cmd,"acpi")&&equal(path,"power")&&!*tail){
            acpi_cpu_power_status();serial("BSP idle timer wakeups: ");
            console_number(timer_idle_events);serial("\r\nBSP scheduler ticks: ");
            console_number(timer_ticks);serial("\r\nAtomic physical allocator: ");
            console_number(physical_atomic_mode());serial("\r\n");
        }
        else if(equal(cmd,"cpus")&&!*path)acpi_cpus();
        else if(equal(cmd,"apic")&&!*tail){
            if(!*path)status(acpi_apic_test());
            else if(equal(path,"timer"))status(acpi_timer_test());
            else error(-22);
        }
        else if(equal(cmd,"smp")&&equal(path,"sdk")&&*tail)sdk_run(tail);
        else if(equal(cmd,"smp")&&(equal(path,"elf")||equal(path,"threads")||equal(path,"life")||equal(path,"proc"))&&*tail){
            char *name=word(&tail);tail=rest(tail);uint64_t arg=0;
            if(*tail&&!decimal(tail,&arg))error(-22);
            else{
                int n=vfs_kread(name,file_buffer,sizeof file_buffer);
                if(n<0)error(n);else status(equal(path,"proc")?mp_run_processes(file_buffer,(unsigned)n,arg):equal(path,"life")?mp_run_lifecycle(file_buffer,(unsigned)n,arg):equal(path,"threads")?mp_run_threads(file_buffer,(unsigned)n,arg):mp_run_elf(file_buffer,(unsigned)n,arg));
            }
        }
        else if(equal(cmd,"smp")&&!*tail){
            if(!*path)smp_status();
            else if(equal(path,"start"))status(smp_start());
            else if(equal(path,"run"))status(smp_run());
            else if(equal(path,"user"))status(mp_run());
            else if(equal(path,"scale"))status(mp_run_scale());
            else if(equal(path,"sched"))mp_status();
            else if(equal(path,"tlb"))status(smp_tlb_test());
            else if(equal(path,"latency"))status(smp_latency());
            else if(equal(path,"perf"))mp_perf_status();
            else error(-22);
        }
        else if(equal(cmd,"shutdown")&&equal(path,"confirm")&&!*tail)status(acpi_power(0));
        else if(equal(cmd,"reboot")&&equal(path,"confirm")&&!*tail)status(acpi_power(1));
        else if(equal(cmd,"halt")&&!*path){serial("GhostOS halted\r\n");return 1;}
        else if(equal(cmd,"ls")&&!*tail){
            unsigned cursor_pos=0;struct vfs_dirent e;int rc;
            while((rc=vfs_klist(*path?path:"/",&cursor_pos,&e))==1){
                serial(e.type==VFS_DIR?"d ":"f ");serial(e.name);serial("\r\n");
            }
            if(rc<0)error(rc);
        }else if(equal(cmd,"cat")&&*path&&!*tail){
            int rc=vfs_kread(path,file_buffer,sizeof file_buffer);
            if(rc<0)error(rc);
            else{console_text(file_buffer,(size_t)rc);if(!rc||file_buffer[rc-1]!='\n')serial("\r\n");}
        }else if(equal(cmd,"mkdir")&&*path&&!*tail)status(vfs_kmkdir(path));
        else if(equal(cmd,"touch")&&*path&&!*tail)status(vfs_kcreate(path,0,0));
        else if(equal(cmd,"write")&&*path&&*tail)status(vfs_kcreate(path,(const uint8_t *)tail,length(tail)));
        else if(equal(cmd,"rm")&&*path&&!*tail)status(vfs_kremove(path));
        else if(equal(cmd,"run")&&*path){
            uint64_t arg;
            if(!decimal(tail,&arg))serial("error: expected numeric argument\r\n");
            else run(path,arg,0);
        }else serial("error: unknown command or arguments\r\n");
    }
}
