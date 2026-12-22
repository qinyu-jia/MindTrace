"""Apply only to the extracted project copy. Preserve original CRLF and comments."""
import difflib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
rel = "src/vizdoom/src/g_game.cpp"
file = ROOT / "engine/ViZDoom-1.3.3" / rel
raw = file.read_bytes()
old = raw.decode("latin1").replace("\r\n", "\n")
anchor = "\tAActor *mo = P_SpawnPlayer(spot, playernum);"
insert = """	// MindTrace opt-in for separated arenas. G_CheckSpot rejects type 0,
	// but FPlayerStart stores 0 for every DM start. Preserve the usual draw,
	// then avoid overlapping an earlier seat on the initial spawn only.
	if (!players[playernum].mo && Args->CheckParm("-mt_distinct_starts"))
	{
		unsigned int start = 0;
		while (start < selections && spot != &deathmatchstarts[start]) ++start;
		for (unsigned int d = 0; d < selections; ++d)
		{
			FPlayerStart *candidate = &deathmatchstarts[(start + d) % selections];
			FPlayerStart probe = *candidate;
			probe.type = playernum + 1;
			if (G_CheckSpot(playernum, &probe))
			{
				spot = candidate;
				break;
			}
		}
	}
"""
if insert not in old:
    if old.count(anchor) != 1:
        raise ValueError("Unexpected ViZDoom revision")
    new = old.replace(anchor, insert + anchor)
    patch = difflib.unified_diff(old.splitlines(True), new.splitlines(True), "a/"+rel, "b/"+rel)
    (ROOT / "engine/mindtrace-starts.patch").write_bytes("".join(patch).encode("latin1"))
    ending = "\r\n" if b"\r\n" in raw else "\n"
    file.write_bytes(new.replace("\n", ending).encode("latin1"))
