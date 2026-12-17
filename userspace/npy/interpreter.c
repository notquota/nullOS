/* NPy: deliberately bounded interpreter for a subset of legacy Python.
 * No host service, imports, filesystem writes or ambient file access. */
#include "../compat/linux.h"
enum { TEXT=128, MAXLINES=512, VARS=64, LIMIT=16384 };
typedef struct { long n; int string; char text[TEXT]; } Value;
typedef struct { char name[32]; Value val; } Var;
typedef struct { char *s; unsigned indent,number; } Line;
static char source[LIMIT+2],*p;
static Line lines[MAXLINES];
static Var vars[VARS];
static unsigned count,nvars,where,steps,depth;
static const char *error;
static int eq(const char *a,const char *b){
    while(*a && *a==*b){a++;b++;}
    return *a==*b;
}
static void fail(const char *s){if(!error)error=s;}
static void emit(const char *s){if(!error && say(s))fail("output limit");}
static void space(void){while(*p==' '||*p=='\t')p++;}
static int alpha(char c){return c=='_'||(c>='A'&&c<='Z')||(c>='a'&&c<='z');}
static int digit(char c){return c>='0'&&c<='9';}
static int take(const char *s){
    space();char *q=p;
    for(const char *a=s;*a;a++)if(*q++!=*a)return 0;
    if(alpha(*s)&&(alpha(*q)||digit(*q)))return 0;
    p=q;return 1;
}
static void expect(const char *s){if(!take(s))fail("syntax error");}
static void end(void){space();if(*p && *p!='#')fail("unexpected text");}
static void name(char *s){
    space();unsigned i=0;
    if(!alpha(*p))fail("expected identifier");
    while(alpha(*p)||digit(*p)){
        if(i==31){fail("name too long");break;}
        s[i++]=*p++;
    }
    s[i]=0;
}
static Var *lookup(const char *s,int create){
    for(unsigned i=0;i<nvars;i++)if(eq(s,vars[i].name))return &vars[i];
    if(!create || nvars==VARS){fail(create?"too many variables":"unknown variable");return &vars[0];}
    Var *v=vars+nvars++;
    for(unsigned i=0;s[i];i++)v->name[i]=s[i];
    return v;
}
static Value num(long n){Value v={.n=n};return v;}
static void add(Value *v,char c){
    if(v->n>=TEXT-1){fail("string too long");return;}
    v->text[v->n++]=c;v->text[v->n]=0;
}
static Value string(Value v){
    if(v.string)return v;
    Value s={.string=1};char buf[32];
    if(v.n<0)add(&s,'-');
    char *q=decimal(buf+32,v.n<0?0ul-(unsigned long)v.n:(unsigned long)v.n);
    while(*q)add(&s,*q++);
    return s;
}
static long integer(Value v){
    if(v.string){fail("integer required");return 0;}
    return v.n;
}
static long digits(void){
    long n=0;
    if(!digit(*p))fail("expected integer");
    while(digit(*p)){
        if(__builtin_mul_overflow(n,10L,&n)||__builtin_add_overflow(n,(long)(*p-'0'),&n)){
            fail("integer overflow");return 0;
        }
        p++;
    }
    return n;
}
static Value expr(unsigned prec);
static Value atom(void){
    space();
    if(take("(")){Value v=expr(0);expect(")");return v;}
    if(take("-")){
        long n=integer(expr(4));
        if(__builtin_sub_overflow(0L,n,&n))fail("integer overflow");
        return num(n);
    }
    if(digit(*p))return num(digits());
    if(*p=='\''||*p=='"'){
        char quote=*p++;Value v={.string=1};
        while(*p && *p!=quote && !error){
            char c=*p++;
            if(c=='\\'){
                if(!*p)break;
                c=*p++;
                if(c=='n')c='\n';
                else if(c=='t')c='\t';
                else if(c!='\\' && c!='"' && c!='\'')fail("unsupported escape");
            }
            add(&v,c);
        }
        if(*p!=quote)fail("unterminated string");else p++;
        return v;
    }
    char key[32];name(key);
    if(MODE==2 && (eq(key,"True")||eq(key,"False")))return num(eq(key,"True"));
    if(!take("("))return lookup(key,0)->val;
    Value a=expr(0);expect(")");
    if(eq(key,"len") && a.string)return num(a.n);
    if(eq(key,"str"))return string(a);
    if(eq(key,"int")){
        if(!a.string)return a;
        char *saved=p;p=a.text;space();int neg=take("-");
        long n=digits();space();if(*p)fail("bad integer");p=saved;
        return num(neg?-n:n);
    }
    fail("unsupported function or argument");return num(0);
}
static Value combine(Value a,char op,int pair,Value b){
    if(op=='='||op=='!'||op=='<'||op=='>'){
        int cmp=(a.n>b.n)-(a.n<b.n);
        if(a.string!=b.string){
            if(op!='=' && op!='!')fail("mixed comparison");
            cmp=1;
        }else if(a.string){
            unsigned i=0;
            while(a.text[i] && a.text[i]==b.text[i])i++;
            cmp=(unsigned char)a.text[i]-(unsigned char)b.text[i];
        }
        return num(op=='='?cmp==0:op=='!'?cmp!=0:op=='<'?cmp<pair:cmp> -pair);
    }
    if(a.string && b.string && op=='+'){
        for(long j=0;j<b.n;j++)add(&a,b.text[j]);
        return a;
    }
    if(op=='*' && a.string!=b.string){
        if(b.string){Value tmp=a;a=b;b=tmp;}
        Value v={.string=1};
        if(a.n)for(long j=0;j<b.n && !error;j++)for(long i=0;i<a.n;i++)add(&v,a.text[i]);
        return v;
    }
    long x=integer(a),y=integer(b),z=0;
    if(op=='/'||op=='%'){
        if(!y){fail("division by zero");return num(0);}
        if(x==INT64_MIN && y==-1){fail("integer overflow");return num(0);}
        long r=x%y;int adjust=r && ((x<0)!=(y<0));
        z=op=='/'?x/y-adjust:(adjust?r+y:r);
    }else if(op=='+'?__builtin_add_overflow(x,y,&z):op=='-'?__builtin_sub_overflow(x,y,&z):
             __builtin_mul_overflow(x,y,&z))fail("integer overflow");
    return num(z);
}
static Value expr(unsigned prec){
    if(error || depth>=16){fail("expression too deep");return num(0);}
    depth++;
    Value v=atom();
    while(!error){
        space();char op=*p;
        unsigned rank=(op=='*'||op=='/'||op=='%')?3:(op=='+'||op=='-')?2:
            (op=='<'||op=='>'||op=='='||op=='!')?1:0;
        if(rank<=prec)break;
        p++;
        int pair=rank==1 && *p=='=';
        if(pair)p++;
        if(!pair && (op=='!'||op=='=')){fail("expected == or !=");break;}
        if(MODE==2 && op=='/' && *p=='/')p++;
        Value rhs=expr(rank);
        if(!error)v=combine(v,op,pair,rhs);
    }
    depth--;return v;
}
static void simple(void){
    if(take("pass")){end();return;}
    if(take("print")){
        space();
        if(*p && *p!='#'){
            for(;;){
                Value v=string(expr(0));emit(v.text);
                if(error || !take(","))break;
                emit(" ");space();if(!*p || *p=='#')return;
            }
        }
        end();emit("\n");return;
    }
    char key[32];name(key);space();
    char op=0;
    if(MODE==2 && (*p=='+'||*p=='-'||*p=='*'||*p=='/'||*p=='%'))op=*p++;
    expect("=");Value v=expr(0);end();
    if(error)return;
    Var *dst=lookup(key,!op);
    if(!error)dst->val=op?combine(dst->val,op,0,v):v;
}
static unsigned body(unsigned at,unsigned stop){
    unsigned i=at+1;
    while(i<stop && lines[i].indent>lines[at].indent)i++;
    if(i==at+1)fail("expected indented block");
    return i;
}
static int tick(void){
    if(++steps>50000)fail("step limit reached");
    return !error;
}
static void run(unsigned at,unsigned stop,unsigned level){
    if(at>=stop || error)return;
    if(level>12){fail("too many nested blocks");return;}
    unsigned indent=level?lines[at].indent:0;
    while(at<stop && !error){
        where=lines[at].number;p=lines[at].s;
        if(!tick())return;
        if(lines[at].indent!=indent){fail("unexpected indentation");return;}
        int loop=take("while");
        if(loop || take("if")){
            char *condition=p;unsigned next=body(at,stop);
            int yes=0;
            do{
                p=condition;where=lines[at].number;
                yes=expr(0).n!=0;expect(":");end();
                if(!yes || error)break;
                run(at+1,next,level+1);
            }while(loop && tick());
            if(!loop && next<stop && lines[next].indent==indent){
                p=lines[next].s;
                if(take("else")){
                    where=lines[next].number;expect(":");end();
                    unsigned after=body(next,stop);
                    if(!yes)run(next+1,after,level+1);
                    next=after;
                }
            }
            at=next;
        }else if(take("for")){
            char key[32];name(key);expect("in");
            if(!take("range"))expect("xrange");
            expect("(");long start=0,limit=integer(expr(0)),step=1;
            if(take(",")){
                start=limit;limit=integer(expr(0));
                if(take(","))step=integer(expr(0));
            }
            expect(")");expect(":");end();
            if(!step)fail("zero range step");
            unsigned next=body(at,stop);
            for(long i=start;(step>0?i<limit:i>limit) && tick();){
                lookup(key,1)->val=num(i);
                run(at+1,next,level+1);
                if(__builtin_add_overflow(i,step,&i))break;
            }
            at=next;
        }else{simple();at++;}
    }
}
int main(int argc,char **argv){
    if(argc!=2){say("NPy expects one script\n");return 2;}
    if(eq(argv[1],"--version"))return say(MODE==2?"NPy 14.2 (Python 2 subset)\n":"NPy 14.2 (Python 1 subset)\n");
    long fd=call3(257,-100,(long)argv[1],0);
    if(fd<0){say("Cannot open script\n");return 2;}
    unsigned used=0;
    while(used<=LIMIT){
        long n=call3(0,fd,(long)(source+used),LIMIT+1-used);
        if(n<0){say("Read failed\n");return 2;}
        if(!n)break;
        used+=(unsigned)n;
    }
    call3(3,fd,0,0);
    if(used>LIMIT){say("Script exceeds 16 KiB\n");return 2;}
    for(unsigned i=0;i<used;i++)if(!source[i]){say("NUL in script\n");return 2;}
    unsigned row=1;
    for(unsigned i=0;i<used;row++){
        unsigned begin=i;
        while(i<used && source[i]!='\n')i++;
        source[i++]=0;
        if(i>=2 && source[i-2]=='\r')source[i-2]=0;
        char *q=source+begin;unsigned col=0;
        while(*q==' '||*q=='\t'){col=*q==' '?col+1:(col+8)&~7u;q++;}
        if(*q && *q!='#'){
            if(count==MAXLINES){say("Too many lines\n");return 2;}
            lines[count++]=(Line){q,col,row};
        }
    }
    run(0,count,0);
    if(!error)return 0;
    char buf[32];say("NPy line ");say(decimal(buf+32,where));say(": ");say(error);say("\n");return 1;
}
