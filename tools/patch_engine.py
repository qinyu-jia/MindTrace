"""Apply the reversible, observation-only patch to the extracted 1.3.3 sources."""
import difflib
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
SRC=ROOT/'engine/ViZDoom-1.3.3/src/vizdoom/src'
SNIPPET=r'''
// MindTrace observation side channel. Only the experiment's host writes.
static unsigned mtSequence = 0;
void MT_Event(const char *kind, AActor *actor, AActor *target, AActor *origin, int amount, bool splash) {
    if (consoleplayer != 0 || gamestate != GS_LEVEL) return;
    const char *path = std::getenv("MINDTRACE_EVENTS");
    if (!path || !*path) return;
    static FILE *output = std::fopen(path, "w");
    if (!output) return;
    AActor *places[] = {actor, target, origin};
    int slots[] = {0, 0};
    for (int j=0; j<2; ++j)
        for (int i=0; places[j] && i<MAXPLAYERS; ++i)
            if (playeringame[i] && players[i].mo == places[j]) slots[j] = i+1;
    auto x = [](AActor *p) { return p ? double(p->X()) / 65536.0 : 0.; };
    auto y = [](AActor *p) { return p ? double(p->Y()) / 65536.0 : 0.; };
    const double yaw = target ? double(target->angle) * (360.0/4294967296.0) : 0.;
    std::fprintf(output, "{\"seq\":%u,\"tic\":%d,\"kind\":\"%s\",\"actor\":%d,\"target\":%d,"
        "\"x\":%.4f,\"y\":%.4f,\"vx\":%.4f,\"vy\":%.4f,\"dx\":%.4f,\"dy\":%.4f,"
        "\"yaw\":%.4f,\"origin_valid\":%d,\"amount\":%d,\"splash\":%d}\n",
        ++mtSequence, level.maptime+1, kind, slots[0], slots[1], x(origin), y(origin), x(target), y(target),
        origin && !splash && (origin->flags & MF_MISSILE) ? double(origin->velx)/65536.0 : 0.,
        origin && !splash && (origin->flags & MF_MISSILE) ? double(origin->vely)/65536.0 : 0.,
        yaw, origin != NULL, amount, splash);
    std::fflush(output);
}
AActor *mtBlast = NULL;
'''
HEADER='void MT_Event(const char *kind, AActor *actor, AActor *target, AActor *origin, int amount=0, bool splash=false);\nextern AActor *mtBlast;\n'
damage='void VIZ_LogDmg(AActor *target, AActor *inflictor, AActor *source, int amount){'
radius='\twhile ((thing = it.Next()))'
start='void P_RadiusAttack(AActor *bombspot'
fire='\tP_SetPsprite (player, ps_weapon, state);'
death='\t\tClientObituary (this, inflictor, source, dmgflags);'

def edit(name,s):
    if name=='viz_game.h':
        return s.replace('void VIZ_LogDmg(',HEADER+'void VIZ_LogDmg(',1)
    if name=='viz_game.cpp':
        return s.replace('#include <cstdio>','#include <cstdio>\n#include <cstdlib>',1).replace(damage,
            SNIPPET+'\n'+damage+'\n    MT_Event("damage", source, target, inflictor ? inflictor : source, amount, inflictor && inflictor == mtBlast);',1)
    if name=='p_physics.cpp':
        return s
    if name=='p_map.cpp':
        i=s.index(start)
        j=s.index(radius,i)
        return '#include "viz_game.h"\n'+s[:j]+(
            '\tMT_Event("explosion", bombsource, NULL, bombspot);\n'
            '\tstruct RestoreBlast { AActor *previous; ~RestoreBlast() { mtBlast = previous; } } scope = {mtBlast};\n'
            '\tmtBlast = bombspot;\n')+s[j:]
    if name=='p_pspr.cpp':
        i=s.index('void P_FireWeapon (')
        j=s.index(fire,i)
        return '#include "viz_game.h"\n'+s[:j]+'\tMT_Event("fire", player->mo, NULL, player->mo);\n'+s[j:]
    return s.replace(death,'\t\tMT_Event("death", source, this, inflictor);\n'+death,1)

def main():
    patch=[]
    for name in ('viz_game.h','viz_game.cpp','p_map.cpp','p_pspr.cpp','p_interaction.cpp'):
        p=SRC/name
        raw=p.read_bytes()
        old=raw.decode('utf8',errors='surrogateescape').replace('\r\n','\n')
        rel=f'src/vizdoom/src/{name}'
        new=edit(name,old)
        assert new!=old
        patch.extend(difflib.unified_diff(old.splitlines(True),new.splitlines(True),'a/'+rel,'b/'+rel))
        p.write_bytes(new.encode('utf8',errors='surrogateescape'))
    (ROOT/'engine/mindtrace-events.patch').write_text(''.join(patch),encoding='utf8',errors='surrogateescape')

if __name__=='__main__':
    main()

