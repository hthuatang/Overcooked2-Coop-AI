using System;
using System.Collections.Generic;
using System.Text;
using UnityEngine;

public sealed partial class StateProbe
{
    // Row-major grid relative to the kitchen plane, updated with the station snapshot.
    static void Survey(Report r, List<Entry> entries)
    {
        Entry chef=entries.Find(e=>e.kind=="ServerChefSynchroniser");
        if(chef==null || !r.ordersAvailable) return;
        int x0=int.MaxValue,x1=int.MinValue,z0=int.MaxValue,z1=int.MinValue;
        foreach(Station s in r.stations) {
            if(s.kind!="ServerAttachStation") continue;
            int x=Mathf.RoundToInt(s.position.x/1.2f), z=Mathf.RoundToInt(s.position.z/1.2f);
            x0=Math.Min(x,x0); x1=Math.Max(x,x1); z0=Math.Min(z,z0); z1=Math.Max(z,z1);
        }
        if(x0>x1 || x1-x0>30 || z1-z0>30) return;
        r.gridX=x0-1; r.gridZ=z0-1; r.gridWidth=x1-x0+3;
        var bits=new StringBuilder();
        for(int z=r.gridZ;z<=z1+1;z++) for(int x=r.gridX;x<=x1+1;x++) {
            Vector3 p=new Vector3(x*1.2f,chef.position.y,z*1.2f);
            RaycastHit hit;
            if(!Physics.Raycast(p+Vector3.up*.28f,Vector3.down,out hit,.56f,
                                Physics.DefaultRaycastLayers,QueryTriggerInteraction.Ignore)
                || hit.normal.y<.8f) { bits.Append('.'); continue; }
            bool blocked=Physics.CheckCapsule(p+Vector3.up*.40f,p+Vector3.up*.78f,.31f,
                                Physics.DefaultRaycastLayers,QueryTriggerInteraction.Ignore);
            bits.Append(blocked?'X':'o');
        }
        r.floorMask=bits.ToString();
    }
}
