# Local HTTP API

GET /api/matches -> [manifest newest first]; manifest={id,created (iso),map:'map01'|'map02',seed,seconds,step:2,fps:35/step,width:400,height:300,players:[{id:'P1',name,traits:{persistence,courage,vigilance,spacing,patience},frags,deaths,hits,damage}],frames:int,engine:str}.
GET /api/matches/{id}/arena -> {walls:[[x1,y1,x2,y2],...],points:[[x,y]...]}.
GET /api/matches/{id}/P1 -> array of {tic,self,visible,events,feedback,brain,body,world:[{same as self},...],truth:[{tic,type,name,actor,target,x,y,amount}]} see brain-api.md. Body={move,aim,weapon,feedback,dodge:[str]}.
GET /api/matches/{id}/P1/0.jpg etc (index).
POST /api/run JSON {map,seconds (10..120),seed(0..2147483647),players:[{name,traits},...] (2..5)} returns {id}; GET /api/status -> {id,state:'running'|'done'|'error'|'idle',progress:0..1,error:str}. GET /ideas .
