/* Lookup is separate from appFile89's full installed package verification. */
static int locate142(const char *name,char *path)
{
    if(!*name || *name=='.' || length(name)>NULLFS_NAME_MAX)return 0;
    for(unsigned j=0;name[j];j++)if(name[j]=='/' || space(name[j]))return 0;
    if(equal(name,"nread")){copy_string(path,name);return 1;}
    struct nullfs_entry e,d;
    path85(path,"/bin",name);
    if(nullfs_lookup(path,&e) && e.type==NULLFS_FILE)return 1;
    unsigned found=0;
    for(unsigned i=0;i<NULLFS_ROOT_ENTRIES;i++){
        if(!nullfs_entry_at_path("/apps",i,&d) || d.type!=NULLFS_DIRECTORY || !nname(d.name))continue;
        char base[48],candidate[104];
        path85(base,"/apps",d.name);
        path85(candidate,base,name);
        if(!nullfs_lookup(candidate,&e) || e.type!=NULLFS_FILE)continue;
        if(found)return -1;
        copy_string(path,candidate);found++;
    }
    return (int)found;
}
static const char *python142(char *args,char *cmd){
        bool one=args[0]=='-' && args[1]=='1' && (!args[2] || space(args[2]));
        if(one || (args[0]=='-' && args[1]=='2' && (!args[2] || space(args[2]))))args=split(args);
        if(!*args || (*args=='-' && !equal(args,"--version"))){
            return 0;
        }
        copy_string(cmd,one?"/apps/npy/python1 ":"/apps/npy/python2 ");
        if(!equal(args,"--version"))append85(cmd,"--file ");
        return args;
}
static void launch142(struct vga_console *c,char *cwd,unsigned uid,const char *name,char *args)
{
    if(uid){print_line(c,"Use sudo to launch installed programs.");return;}
    char path[104],cmd[SHELL_LINE_CAPACITY+128];
    if(equal(name,"python")){
        const char *script=python142(args,cmd);
        if(!script){print_line(c,"python [-1|-2] FILE.py | --version (default -2)");return;}
        args=(char*)script;
    }else{
        int match=locate142(name,path);
        if(match<0){print_line(c,"Multiple packages match. Use lx or exec with the full path.");return;}
        if(!match){print_line(c,"Command not found. Use help or ast installed.");return;}
        copy_string(cmd,path);append85(cmd," ");
    }
    if(length(cmd)+length(args)>=sizeof cmd){print_line(c,"Arguments too long.");return;}
    append85(cmd,args);
    execute142(c,cwd,uid,false,false,cmd,true);
}
