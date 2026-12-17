/* The outer signed pkgstore binds the archive, its compiled companion
 * and all NPKG bytes. The inner NPKG2 hashes cover decompressed groups. */
static bool suffix143(const char *s,const char *tail){
    unsigned a=length(s),b=length(tail);
    return a>b && equal(s+a-b,tail);
}
static bool ext143(const char *s){
    return suffix143(s,".npkg") || suffix143(s,".deb") || suffix143(s,".tar") ||
        suffix143(s,".tar.gz") || suffix143(s,".tar.xz") || suffix143(s,".tar.zst") ||
        suffix143(s,".tar.bz2");
}
static bool store143(struct vga_console *c,Info85 *v){
    tx85.c=c;
    return exists85("/apps/pkgstore/.npkg") && local85("pkgstore",v,true) && is285(bytes713,8);
}
static bool sync143(struct vga_console *c){
    Info85 v;
    if(!store143(c,&v))return false;
    /* On first use, leave any pre-existing unrelated files intact. */
    const char *marker="/packages/.managed";
    const char *label="NullOS pkgstore v1";
    if(!nsame(marker,label,length(label))){
        if(exists85(marker))return false;
        for(unsigned i=0;i<v.nf;i++){
            char dest[80];path85(dest,"/packages",v.files[i].name);
            if(exists85(dest) && !file85(dest,&v.files[i],bytes713))return false;
        }
        if(!ncreate(marker,label,length(label)))return false;
    }
    for(unsigned i=0;i<v.nf;i++){
        const File85 *f=&v.files[i];
        char dest[80],src[80];
        path85(dest,"/packages",f->name);
        path85(src,"/apps/pkgstore",f->name);
        if(file85(dest,f,bytes713))continue;
        if(!f->size || f->size>1048576)return false;
        unsigned n;
        void *data=read89(src,1048576,&n);
        if(!data)return false;
        bool ok=n==f->size && (exists85(dest)?nullfs_write_file(dest,data,n):ncreate(dest,data,n));
        kvfree(data);
        if(!ok || !file85(dest,f,bytes713))return false;
    }
    return true;
}
void packages143_login(struct vga_console *c){
    if(exists85("/apps/pkgstore") && !sync143(c))
        print_line(c,"Package cache incomplete. Check space and run pkg sync.");
}
static bool bound143(const Info85 *v,const char *name,char *path){
    for(unsigned i=0;i<v->nf;i++)if(equal(name,v->files[i].name)){
        path85(path,"/packages",name);
        return file85(path,&v->files[i],bytes713);
    }
    return false;
}
static bool extract143(const uint8_t *raw,unsigned size,const char *wanted,
                       uint8_t *image,unsigned *imageSize,char *entry){
    if(size<44 || !is285(raw,size) || raw[31] || !nname((const char*)raw+8) ||
       !be713(raw+32))return false;
    unsigned nf=be713(raw+36),nd=be713(raw+40);
    if(!nf || nf>16 || nd>8 || size<44+28*nd)return false;
    unsigned pos=44,total=0;
    for(unsigned i=0;i<nd;i++,pos+=28){
        Info85 dep;
        if(raw[pos+23] || !nname((const char*)raw+pos) ||
           !local85((const char*)raw+pos,&dep,true) || dep.version<be713(raw+pos+24))return false;
    }
    unsigned offsets[16];
    for(unsigned i=0;i<nf;i++){
        if(size-pos<52 || !nleaf(raw+pos))return false;
        offsets[i]=pos;
        unsigned n=be713(raw+pos+48);
        if(n>LIMIT85-total)return false;
        total+=n;pos+=52;
        unsigned groups=(n+GROUP85-1)/GROUP85;
        if(groups>(size-pos)/32)return false;
        pos+=32*groups;
    }
    if(pos>DOC85)return false;
    *imageSize=0;
    for(unsigned i=0;i<nf;i++){
        unsigned at=offsets[i],n=be713(raw+at+48);
        const char *leaf=(const char*)raw+at;
        bool select=!*imageSize && (!*wanted || equal(leaf,wanted)) && n>=64 && n<=524288;
        for(unsigned j=0;j<n;j+=GROUP85){
            if(size-pos<2)return false;
            unsigned enc=raw[pos]*256u+raw[pos+1];pos+=2;
            unsigned part=n-j<GROUP85?n-j:GROUP85;
            if(!enc || enc>size-pos || enc>GROUP85+1 || !unpack85(raw+pos,enc,part) ||
               !hash85(tx85.buf,part,raw+at+52+32*(j/GROUP85)))return false;
            if(!j && (part<4 || be713(tx85.buf)!=0x7f454c46))select=false;
            if(select)for(unsigned k=0;k<part;k++)image[j+k]=tx85.buf[k];
            pos+=enc;
        }
        if(select){*imageSize=n;copy_string(entry,leaf);}
    }
    return pos==size && *imageSize;
}
static void package143(struct vga_console *c,char *cwd,const char *arg,char *args){
    char path[SHELL_PATH_CAPACITY],leaf[56],entry[48],line[SHELL_LINE_CAPACITY+56];
    const char *name=arg,*wanted="";
    if(*arg=='/' || *arg=='.'){
        if(!resolve_path(cwd,arg,path) || !ancestor("/packages",path) || length(path)<=10)goto bad;
        name=path+10;
    }
    if(!ext143(name) || length(name)>47)goto bad;
    copy_string(leaf,name);
    Info85 store;
    if(!store143(c,&store) || !bound143(&store,leaf,path))goto bad;
    if(!suffix143(leaf,".npkg")){
        if(length(leaf)>42)goto bad;
        append85(leaf,".npkg");
        if(!bound143(&store,leaf,path))goto bad;
    }
    if(length(args)>=7 && crypto_equal((const uint8_t*)args,(const uint8_t*)"--entry",7)
       && (!args[7] || space(args[7]))){
        args=split(args);wanted=args;args=split(args);
        if(!*wanted){print_line(c,"Expected --entry MEMBER");return;}
    }
    unsigned size,n;
    uint8_t *raw=read89(path,1048576,&size);
    if(!raw)goto bad;
    uint8_t *image=kvmalloc(524288);
    bool ok=image && extract143(raw,size,wanted,image,&n,entry);
    kvfree(raw);
    if(ok && length(entry)+length(args)+2<=sizeof line){
        copy_string(line,entry);append85(line," ");append85(line,args);
        exec143(c,cwd,0,false,false,line,true,image,n);
    }else print_line(c,"No valid ELF entry, missing dependency, bad group or insufficient memory.");
    if(image)kvfree(image);
    return;
bad:
    print_line(c,"Expected a verified /packages file. Try pkg sync and ls /packages.");
}
