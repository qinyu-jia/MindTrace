# Brain JSON contract v1

Brain(traits:dict, arena, seed:int, *, config=None).step(obs:dict) -> dict.
One instance per participant per match. No global state. Advances on every observation.
arena.points (sequence of walkable xy), arena.visible(a,b), arena.distance(a,b) possibly math.inf, arena.clear(a,b).
traits: persistence, courage, vigilance, spacing, patience in [0,1].
obs: tic (35Hz), self:{id,x,y,yaw,hp,armor,weapon,ammo,weapons,dead,life,frags,deaths}, visible:[{id,kind,x,y,vx,vy,yaw,weapon,injury,name}], events:[{type,tic,yaw,amount,source,name,strength}], feedback:str, gone:[id].
Return fields (always present, player observes own brain only):

    {
      "goal":"消灭敌人",
      "tactic":"检查",
      "target":"P2",
      "focus":"P3",
      "reason":"侧面新威胁 ...",
      "destination":[36,56],
      "look":[149,33],
      "fire":true,
      "attention":[{"id":"P3","name":"选手 P3","kind":"enemy","priority":76.4,"weight":35,"source":"眼前","why":"...","rank":1}],
      "memory":[{"id":"P2","name":"选手 P2","kind":"enemy","seen":81,"recalled":null,"count":1,"confidence":0.6,"detail":"...","x":12,"y":22}],
      "experience":[{"id":"P3","name":"选手 P3","kind":"enemy","seen":10,"count":4,"danger":0.76,"detail":"..."}],
      "changes":["一级 · 选手 P3 ..."],
      "options":[{"goal":"消灭敌人","tactic":"检查","target":"P2","focus":"P3","score":37.2,"terms":{"收益":45.2,"风险":-8},"why":"..."}],
      "rejected":["..."]
    }

goal/tactic in Chinese (death both "重生中"). target (long-term) and focus (short-term) string id or null. destination and look nullable. attention includes **ignored** (weight:0) at end. weight is percent, rank 1-based; source e.g. 眼前、记忆、听觉、痛觉. Memory list order = slots. x,y optional/null. danger, confidence 0..1. options sorted descending, winner first (none during death); terms signed, may vary per candidate, sum to score. changes/rejected lists may be empty.
