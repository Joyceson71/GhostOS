long counter=7;
static long value=11;
static long *volatile ptr=&value;
long ghost_add(long x){return x+counter++ + *ptr;}
long ghost_local(void){return ++*ptr;}
