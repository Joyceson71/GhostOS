#!/usr/bin/env python3
"""Local development package smoke check. No installation or signature attestation."""
import argparse
import hashlib
import gzip
import os
from pathlib import Path
import subprocess
import sys
import tarfile
import tempfile
from compression import zstd

INIT_SOURCE = r"""
#include <stdio.h>
#include <sys/utsname.h>
#include <sys/reboot.h>
#include <unistd.h>
#include <fcntl.h>
#include <errno.h>
#include <sys/syscall.h>
#include <sys/mount.h>
#include <sys/stat.h>
int main(void) {
    struct utsname u;
    if (uname(&u) != 0) return 1;
    if (mkdir("/sys", 0755) != 0 || mount("sysfs", "/sys", "sysfs", 0, NULL) != 0) {
        perror("mount sysfs"); return 4;
    }
    int policy = open("/sys/module/module/parameters/sig_enforce", O_RDONLY);
    char enforced = 0;
    if (policy < 0 || read(policy, &enforced, 1) != 1 || enforced != 'Y') {
        fputs("Module signature enforcement not active\n", stderr); return 5;
    }
    close(policy);
    int fd = open("/loop-unsigned.ko", O_RDONLY | O_CLOEXEC);
    if (fd < 0) { perror("open unsigned fixture"); return 6; }
    int rc = syscall(SYS_finit_module, fd, "", 0);
    int error = errno;
    close(fd);
    if (rc != -1 || error != EKEYREJECTED) {
        fprintf(stderr, "Unsigned module rejection failed: %d %d\n", rc, error);
        return 7;
    }
    puts("GHOSTKERNEL_UNSIGNED_MODULE_REJECTED name=loop");
    fd = open("/loop.ko", O_RDONLY | O_CLOEXEC);
    if (fd < 0) { perror("open loop"); return 2; }
    if (syscall(SYS_finit_module, fd, "", 0) != 0) {
        perror("finit_module loop"); close(fd); return 3;
    }
    close(fd);
    printf("GHOSTKERNEL_SIGNED_MODULE_OK name=loop\n");
    printf("GHOSTKERNEL_BOOT_OK release=%s\n", u.release);
    fflush(stdout);
    sync();
    reboot(RB_POWER_OFF);
    return 1;
}
"""
MODULE_SUFFIXES=(".ko",".ko.zst",".ko.xz",".ko.gz")
CANDIDATE_RECIPE_SHA256="8e2aff7f9961c46216c59613ac2470eb617d75badde4bfea8949f243617a4bbe"
# Bind each development release to its independently reviewed build recipe.
# This does not change the release repository's exact 1.1 package pin.
PATCHED_RECIPE_SHA256="3cf43b611ef1d8a23da956693aa126cea067b388d7cb124fb3d7c2b926144c02"
HEADERS_RECIPE_SHA256="e9a6923bb95ea604f6fe4915feb2aff8a6912072643e6756a2a40498c7336fad"
CANDIDATES={
    "7.3.7.arch1-1.1":("7.3.7-arch1-1.1-ghostos",CANDIDATE_RECIPE_SHA256),
    "7.3.7.arch1-1.2":("7.3.7-arch1-1.2-ghostos",PATCHED_RECIPE_SHA256),
    "7.3.7.arch1-1.3":("7.3.7-arch1-1.3-ghostos",HEADERS_RECIPE_SHA256),
}
def candidate_recipe(version,release):
    expected=CANDIDATES.get(version)
    if expected is None or expected[0]!=release:
        raise ValueError("Unreviewed GhostKernel version/release combination")
    return expected[1]

def verify_candidate_recipe(buildinfo,version,release):
    if buildinfo.get("pkgbuild_sha256sum")!=[candidate_recipe(version,release)]:
        raise ValueError("Build recipe hash mismatch")

# makepkg format 2 records these fields for each member of a split build.
# Package-specific name and options may differ; metadata is not attestation.
def paired_build_context(info):
    single=("format","builddate","builddir","startdir","buildtool","buildtoolver","packager")
    multiple=("buildenv","installed")
    result={}
    for key in single:
        values=info.get(key,[])
        if len(values)!=1 or not values[0].strip():
            raise ValueError("Missing or ambiguous build context: "+key)
        result[key]=tuple(values)
    if result["format"]!=("2",) or not result["builddate"][0].isascii() or not result["builddate"][0].isdigit():
        raise ValueError("Invalid build context format or timestamp")
    for key in multiple:
        values=info.get(key,[])
        if not values or any(not x.strip() for x in values) or len(set(values))!=len(values):
            raise ValueError("Missing or duplicate build context: "+key)
        result[key]=tuple(sorted(values))
    return result

MODULE_METADATA={"modules.builtin","modules.builtin.modinfo","modules.order","pkgbase","vmlinuz"}

def validate_boot_result(code,output,release):
    expected=[b"GHOSTKERNEL_UNSIGNED_MODULE_REJECTED name=loop",
              b"GHOSTKERNEL_SIGNED_MODULE_OK name=loop",
              ("GHOSTKERNEL_BOOT_OK release="+release).encode()]
    if code or len(output)>1024*1024 or b"Kernel panic" in output:
        raise ValueError("QEMU guest exit, panic or output limit failure")
    if [line for line in output.splitlines() if line.startswith(b"GHOSTKERNEL_")]!=expected:
        raise ValueError("Missing, duplicate, unexpected or reordered boot evidence")
    return expected

def boot(image,release,work):
    source=work/"init.c"
    source.write_text(INIT_SOURCE)
    init=work/"init"
    subprocess.run(["/usr/bin/gcc","-static","-O2","-Wall","-Wextra","-o",str(init),str(source)],check=True,timeout=30)
    archive=subprocess.run(["/usr/bin/cpio","--null","-o","-H","newc","--quiet"],input=b"init\0loop.ko\0loop-unsigned.ko\0",cwd=work,check=True,capture_output=True,timeout=15).stdout
    ramfs=work/"initramfs.cpio.gz"
    ramfs.write_bytes(gzip.compress(archive,mtime=0))
    if not os.access("/dev/kvm",os.R_OK|os.W_OK):
        raise ValueError("KVM access required; no automatic fallback")
    log=work/"boot.log"
    with log.open("wb") as stream:
        result=subprocess.run(["/usr/bin/timeout","--kill-after=5s","45s","/usr/bin/nice","-n","10",
            "/usr/bin/qemu-system-x86_64","-accel","kvm","-cpu","host","-smp","1","-m","512",
            "-nodefaults","-display","none","-serial","stdio","-monitor","none","-nic","none",
            "-no-reboot","-kernel",str(image),"-initrd",str(ramfs),
            "-append","console=ttyS0 rdinit=/init panic=1 module.sig_enforce=1 quiet"],stdout=stream,stderr=subprocess.STDOUT,timeout=55)
    with log.open("rb") as stream:
        output=stream.read(1024*1024+1)
    if len(output)>1024*1024:raise ValueError("Guest output limit exceeded")
    for line in validate_boot_result(result.returncode,output,release):
        print(line.decode(),flush=True)
    print("Minimal guest userspace reached; no disks or networking attached.",flush=True)

def digest(path):
    with path.open("rb") as f:return hashlib.file_digest(f,"sha256").hexdigest()

def verify_inventory(order,packed):
    expected=order.decode().splitlines()
    if not expected or any(not name.startswith("kernel/") or not name.endswith(".ko") or
            any(part in ("",".","..") for part in name.split("/")) for name in expected):
        raise ValueError("Invalid modules.order entry")
    if len(expected)!=len(set(expected)) or set(expected)!=packed:
        raise ValueError("Packaged module inventory differs from modules.order")

PROJECT_SIGNER="EC8BD28334A48E3115C43FF2925C7CC07B4B013E"
SIGNED_CANDIDATE_PINS={
    "7.3.7.arch1-1.1":"86258e4680666bd06c4a5d9554f660ce16047b48e3225fb21a3e57e31047cac8",
    "7.3.7.arch1-1.2":"a192526ddfd7d26a203b535185a68adf300ab8123a14088ca7dd9477c840a83f",
}
def check_signed_candidate_identity(package,version,digest):
    expected="linux-ghostos-"+version+"-x86_64.pkg.tar.zst"
    if package.name!=expected or SIGNED_CANDIDATE_PINS.get(version)!=digest:
        raise ValueError("Signed candidate does not match the exact verified package")

SIGNATURE_MARKER=b"~Module signature appended~\n"

def unsigned_fixture(raw):
    # Linux module_signature trailer: 8 metadata bytes, big-endian u32 length,
    # followed by the fixed marker. Remove only from the disposable guest copy.
    if not raw.endswith(SIGNATURE_MARKER):raise ValueError("Module signature marker missing")
    trailer=len(raw)-len(SIGNATURE_MARKER)-12
    if trailer<4:raise ValueError("Module signature trailer truncated")
    header=raw[trailer:trailer+12]
    length=int.from_bytes(header[8:],"big")
    if header[:8]!=bytes((0,0,2,0,0,0,0,0)) or not 0<length<trailer-4:
        raise ValueError("Unexpected module signature trailer")
    return raw[:trailer-length]

def verify_project_signature(package):
    sig=Path(str(package)+".sig")
    if not sig.is_file() or sig.is_symlink() or not 0<sig.stat().st_size<=65536:
        raise ValueError("Project detached package signature missing or unsafe")
    key=Path(__file__).resolve().parents[1]/"keys/ghostos-release-v2.asc"
    with tempfile.TemporaryDirectory(prefix="ghostkernel-signature-") as tmp:
        ring=Path(tmp)/"release.gpg"
        subprocess.run(["/usr/bin/gpg","--batch","--dearmor","--output",str(ring),str(key)],check=True,timeout=15)
        result=subprocess.run(["/usr/bin/gpgv","--keyring",str(ring),"--status-fd","1",str(sig),str(package)],
            capture_output=True,text=True,timeout=60)
        statuses=[line.split() for line in result.stdout.splitlines() if line.startswith("[GNUPG:] ")]
        if result.returncode or not any(len(row)>11 and row[1]=="VALIDSIG" and row[-1]==PROJECT_SIGNER for row in statuses) or any(
            len(row)>1 and row[1] in {"REVKEYSIG","EXPKEYSIG","EXPSIG","KEYREVOKED","KEYEXPIRED","SIGEXPIRED"} for row in statuses):
            raise ValueError("Package not signed by authorized GhostOS release key")
    print("GhostOS project package signature verified.",flush=True)

def verify(package,base,version,release,require_signature=False,paired_context=None):
    if not package.is_file() or package.is_symlink():raise ValueError("Regular finished package required")
    if base=="linux-ghostos":candidate_recipe(version,release)
    before=digest(package)
    if require_signature:
        check_signed_candidate_identity(package,version,before)
        verify_project_signature(package)
    prefix="usr/lib/modules/"+release+"/"
    allowed_dirs={"usr","usr/lib","usr/lib/modules",prefix.rstrip("/")}
    metadata={".PKGINFO",".MTREE",".BUILDINFO"}
    seen=set();modules=0;small={};sample=None;loop=None;regular=set();packed=set()
    with tempfile.TemporaryDirectory(prefix="ghostkernel-inspect-") as tmp:
        work=Path(tmp)
        image=work/"vmlinuz"
        with tarfile.open(package,"r|zst") as archive:
            for m in archive:
                name=m.name.rstrip("/")
                if name.startswith("/") or any(x in ("",".","..") for x in name.split("/")) or name in seen:
                    raise ValueError("Unsafe or repeated archive path")
                seen.add(name)
                if len(seen)>100000:raise ValueError("Archive inventory limit")
                if m.isdir():
                    if name not in allowed_dirs and not name.startswith(prefix):raise ValueError("Unexpected directory")
                    continue
                relative=name.removeprefix(prefix)
                module=name.startswith(prefix+"kernel/") and name.endswith(MODULE_SUFFIXES)
                if not m.isfile() or not (name in metadata or (name.startswith(prefix) and relative in MODULE_METADATA) or module) or m.mode&0o6000:
                    raise ValueError("Unexpected package member")
                regular.add(name)
                if name in (".PKGINFO",".BUILDINFO",prefix+"pkgbase",prefix+"modules.order"):
                    if m.size>4*1024*1024:raise ValueError("Metadata limit")
                    small[name]=archive.extractfile(m).read()
                elif name==prefix+"vmlinuz":
                    if not 4096<m.size<=64*1024*1024:raise ValueError("Kernel image size")
                    image.write_bytes(archive.extractfile(m).read())
                elif module:
                    modules+=1
                    normalized=relative
                    for suffix in (".zst",".xz",".gz"):
                        if normalized.endswith(suffix):
                            normalized=normalized.removesuffix(suffix)
                            break
                    if normalized in packed:raise ValueError("Duplicate normalized module")
                    packed.add(normalized)
                    if sample is None and m.size<16*1024*1024:
                        sample=work/Path(name).name
                        sample.write_bytes(archive.extractfile(m).read())
                    if normalized=="kernel/drivers/block/loop.ko":
                        if not name.endswith(".ko.zst") or not 0<m.size<=16*1024*1024:
                            raise ValueError("Expected bounded zstd loop module")
                        loop=work/"loop.ko.zst"
                        loop.write_bytes(archive.extractfile(m).read())
        if not metadata.issubset(regular) or not image.is_file() or not modules or sample is None:
            raise ValueError("Incomplete package")
        for name in ("modules.builtin","modules.builtin.modinfo","modules.order","pkgbase"):
            if prefix+name not in regular:raise ValueError("Missing module metadata")
        if small[prefix+"pkgbase"].decode().strip()!=base:raise ValueError("Wrong module package identity")
        info={}
        for line in small[".PKGINFO"].decode().splitlines():
            if " = " in line and not line.startswith("#"):
                k,v=line.split(" = ",1);info.setdefault(k,[]).append(v)
        for key,value in {"pkgname":base,"pkgbase":base,"pkgver":version,"arch":"x86_64"}.items():
            if info.get(key)!=[value]:raise ValueError("Metadata mismatch: "+key)
        if base=="linux-ghostos" and (info.get("replaces") or info.get("conflict")):
            raise ValueError("Unexpected replacement/conflict declaration")
        verify_inventory(small[prefix+"modules.order"],packed)
        buildinfo={}
        for line in small[".BUILDINFO"].decode().splitlines():
            if " = " in line and not line.startswith("#"):
                k,v=line.split(" = ",1);buildinfo.setdefault(k,[]).append(v)
        for key,value in {"pkgname":base,"pkgbase":base,"pkgver":version,"pkgarch":"x86_64"}.items():
            if buildinfo.get(key)!=[value]:raise ValueError("Build metadata mismatch: "+key)
        if base=="linux-ghostos":verify_candidate_recipe(buildinfo,version,release)
        if paired_context is not None and paired_build_context(buildinfo)!=paired_context:
            raise ValueError("Kernel and headers build context mismatch")
        print("Full module inventory matches modules.order; build metadata consistent.",flush=True)
        vermagic=subprocess.check_output(["/usr/bin/modinfo","-F","vermagic",str(sample)],text=True,timeout=10).strip()
        if not vermagic.startswith(release+" "):raise ValueError("Sample module vermagic mismatch")
        if loop is None:raise ValueError("Required loop module missing")
        def module_info(field):
            return subprocess.check_output(["/usr/bin/modinfo","-F",field,str(loop)],text=True,timeout=10).strip()
        if not module_info("vermagic").startswith(release+" ") or module_info("depends") or not module_info("signer"):
            raise ValueError("Loop module metadata mismatch or missing signer")
        with zstd.open(loop,"rb") as stream:
            raw=stream.read(32*1024*1024+1)
        if len(raw)>32*1024*1024 or not raw.startswith(b"\x7fELF"):
            raise ValueError("Invalid decompressed loop module")
        (work/"loop.ko").write_bytes(raw)
        (work/"loop-unsigned.ko").write_bytes(unsigned_fixture(raw))
        # Test full compressed stream separately, including trailing bytes.
        subprocess.run(["/usr/bin/zstd","-tq",str(package)],check=True,timeout=60)
        if digest(package)!=before:raise ValueError("Package changed during verification")
        print("Package metadata and module-tree scope passed:",base,version,flush=True)
        print("Modules:",modules,"sample vermagic:",vermagic,flush=True)
        print("Package SHA-256:",before,flush=True)
        print("Kernel image SHA-256:",digest(image),flush=True)
        print("Development smoke test only; not installed-system validation." if require_signature else "Development smoke test only: no release signature verification.",flush=True)
        boot(image,release,work)
        if base=="linux-ghostos" and version in {"7.3.7.arch1-1.2","7.3.7.arch1-1.3"}:
            abi_args=[sys.executable,"-B",str(Path(__file__).with_name("ghostkernel-tick-abi-smoke.py")),str(image)]
            if version=="7.3.7.arch1-1.3":abi_args.append("--headers-candidate")
            subprocess.run(abi_args,
                           check=True,timeout=130)
        if digest(package)!=before:raise ValueError("Package changed during guest verification")

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("package",type=Path)
    modes=parser.add_mutually_exclusive_group()
    modes.add_argument("--stock-control",action="store_true",help="Verify pinned Arch 7.3.7 control instead")
    modes.add_argument("--patched",action="store_true",help="Verify separately versioned 1.2 candidate, including tick ABI")
    modes.add_argument("--paired-headers",type=Path,help="Verify 1.3 kernel and inspect matching-version headers archive")
    parser.add_argument("--require-project-signature",action="store_true",help="Require authorized detached candidate package signature before boot")
    args=parser.parse_args()
    if args.stock_control and args.require_project_signature:parser.error("Project signature is only for GhostKernel")
    if args.paired_headers and args.require_project_signature:parser.error("1.3 paired mode is development-only; headers signature policy is not implemented")
    package=args.package.absolute()
    if os.geteuid()==0:raise ValueError("Run as a normal user")
    if not package.is_file() or package.is_symlink():raise ValueError("Regular finished package required")
    # Refuse a build in the package's staging directory. This is not a lock;
    # callers must provide a finished, trusted, locally built artifact.
    stage=package.parent.parent.resolve()
    for proc in Path("/proc").glob("[0-9]*"):
        try:
            if proc.stat().st_uid!=os.getuid():continue
            argv=(proc/"cmdline").read_bytes().split(b"\0")
            if not any(Path(os.fsdecode(arg)).name=="makepkg" for arg in argv[:3]):continue
            cwd=(proc/"cwd").resolve(strict=True)
            if cwd==stage or stage in cwd.parents:raise ValueError("Candidate build still active")
        except OSError:pass
    if args.stock_control:
        verify(package,"linux","7.3.7.arch1-1","7.3.7-arch1-1")
    elif args.paired_headers:
        import runpy
        headers=runpy.run_path(str(Path(__file__).with_name("ghostkernel-headers-audit.py")))
        version="7.3.7.arch1-1.3"
        release=CANDIDATES[version][0]
        if (headers["VERSION"],headers["RELEASE"],headers["RECIPE"])!=(version,release,candidate_recipe(version,release)):
            raise ValueError("Kernel and headers verifier identity mismatch")
        header_path=args.paired_headers.absolute()
        if header_path.resolve()==package.resolve():raise ValueError("Distinct kernel and headers required")
        if header_path.parent!=package.parent:raise ValueError("Use finished sibling packages from the same staging directory")
        result=headers["audit"](header_path,include_buildinfo=True)
        context=paired_build_context(result["buildinfo"])
        before=digest(package)
        print("Headers archive passed:",result["sha256"],flush=True)
        verify(package,"linux-ghostos",version,release,paired_context=context)
        if digest(header_path)!=result["sha256"] or digest(package)!=before:raise ValueError("Paired artifacts changed")
        print("Matching version, recipe and recorded build context passed; cryptographic same-build provenance and external module compatibility remain unverified.")
    else:
        version="7.3.7.arch1-1.2" if args.patched else "7.3.7.arch1-1.1"
        release=CANDIDATES[version][0]
        verify(package,"linux-ghostos",version,release,args.require_project_signature)
if __name__=="__main__":
    try:main()
    except (ValueError,OSError,tarfile.TarError,subprocess.SubprocessError) as exc:
        print("FAIL:",exc,file=sys.stderr)
        sys.exit(1)
