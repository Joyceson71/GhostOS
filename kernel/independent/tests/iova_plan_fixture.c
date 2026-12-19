/* Host-only bridge to exercise the actual kernel planner from Rust. */
#include "iova_plan.h"
static struct iova_occupancy occupancy(const uint64_t *words){
    struct iova_occupancy map={0};
    for(unsigned i=0;i<IOVA_WORDS;i++)map.words[i]=words[i];
    return map;
}
int fixture_scatter(uint64_t base,unsigned pages,const uint64_t *words,unsigned n,unsigned *out){
    struct iova_occupancy map=occupancy(words);
    return iova_pick_scatter((struct iova_window){base,pages},&map,n,out);
}
int fixture_extent(uint64_t base,unsigned pages,const uint64_t *words,unsigned n,unsigned align,unsigned boundary,unsigned *out){
    struct iova_occupancy map=occupancy(words);
    return iova_pick_extent((struct iova_window){base,pages},&map,n,align,boundary,out);
}
