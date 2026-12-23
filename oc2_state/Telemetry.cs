using System;
using System.Collections;
using System.Collections.Generic;
using System.Net.Sockets;
using System.Reflection;
using System.Text;
using UnityEngine;

public sealed partial class StateProbe
{
    readonly UdpClient extra = new UdpClient(AddressFamily.InterNetwork);
    [Serializable] public class Report {
        public int sequence, errors, timeLeft=-1, money=-1, page, pages;
        public string scene, flow, version="0.2.4";
        public int gridX,gridZ,gridWidth;
        public string floorMask="";
        public bool ordersAvailable;
        [NonSerialized] public List<Ticket> orders=new List<Ticket>();
        [NonSerialized] public List<Station> stations=new List<Station>();
    }
    [Serializable] public class Ticket {
        public string id, recipe;
        public float remaining, lifetime;
    }
    [Serializable] public class Station {
        public int id;
        public string kind, name, state;
        public Vector3 position;
        public float progress=-1;
        [NonSerialized] public List<Part> contents;
    }
    [Serializable] public class Part {
        public string name, kind, path;
    }
    static void Flatten(object node,List<Part> parts,string path,int depth) {
        if(node==null || depth>8 || parts.Count>=64)
            throw new InvalidOperationException("Invalid container tree");
        string kind=node.GetType().Name;
        if(kind=="NullAssembledNode") return;
        var children=Field(node,"m_composition") as IEnumerable;
        if(children!=null) {
            string parent=path+"/"+kind+":"+Label(Field(node,"m_progress"));
            foreach(object child in children) Flatten(child,parts,parent,depth+1);
            return;
        }
        // The game metadata spells ingredient with an extra i.
        object asset=Field(node,"m_ingriedientOrderNode") ?? Field(node,"m_itemOrderNode");
        parts.Add(new Part {name=Label(asset),kind=kind,path=path});
    }

    static object Field(object obj, params string[] path) {
        foreach(string name in path) {
            if(obj==null) return null;
            FieldInfo f=null;
            for(Type t=obj.GetType(); t!=null && f==null; t=t.BaseType)
                f=t.GetField(name,BindingFlags.DeclaredOnly|BindingFlags.Instance|BindingFlags.NonPublic|BindingFlags.Public);
            if(f==null) return null;
            obj=f.GetValue(obj);
        }
        return obj;
    }
    static string Label(object obj) {
        var asset=obj as UnityEngine.Object;
        return asset ? asset.name : Convert.ToString(obj);
    }
    static string Recipe(object node,int depth) {
        if(node==null || depth>6) return "?";
        var parts=new List<string>();
        foreach(string field in new[]{"m_composition","m_optional"}) {
            var children=Field(node,field) as IEnumerable;
            if(children!=null) foreach(object child in children)
                parts.Add((field=="m_optional"?"?":"")+Recipe(child,depth+1));
        }
        string step=Label(Field(node,"m_cookingStep"));
        return Label(node)+(step==""?"":"@"+step)+(parts.Count==0?"":"("+string.Join(",",parts.ToArray())+")");
    }
    static void Inspect(Report r,MonoBehaviour b,string kind) {
        if(kind.StartsWith("Server") && kind.EndsWith("FlowController")) {
            object team=Field(b,"m_teamMonitor");
            object time=Field(b,"m_roundTimer","m_timeLeft");
            if(time!=null) r.timeLeft=Convert.ToInt32(time);
            if(team==null) return;
            r.flow=kind;
            object score=Field(team,"m_score","TotalMoneyEarned");
            if(score!=null) r.money=Convert.ToInt32(score);
            var orders=Field(team,"m_ordersController","m_activeOrders") as IEnumerable;
            if(orders==null) return;
            r.ordersAvailable=true;
            foreach(object o in orders) r.orders.Add(new Ticket {
                id=Label(Field(o,"ID","m_id")), recipe=Recipe(Field(o,"RecipeListEntry","m_order"),0),
                remaining=Convert.ToSingle(Field(o,"Remaining")), lifetime=Convert.ToSingle(Field(o,"Lifetime"))
            });
            return;
        }
        string state="";
        List<Part> contents=null;
        object progress=null;
        switch(kind) {
            case "ServerIngredientContainer":
                var nodes=Field(b,"m_contents") as IEnumerable;
                if(nodes==null) { state="unknown"; break; }
                contents=new List<Part>();
                foreach(object node in nodes) Flatten(node,contents,"",0);
                state=contents.Count==0?"empty":"filled";
                break;
            case "ServerCookingHandler":
                state=Label(Field(b,"m_ServerData","m_cookingState"));
                progress=Field(b,"m_ServerData","m_cookingProgress"); break;
            case "ServerCookingStation": state=Label(Field(b,"m_isCooking")); break;
            case "ServerPickupItemSpawner": state=Label(Field(b,"m_pickupItemSpawner","m_itemPrefab")); break;
            case "ServerWorkableItem": progress=Field(b,"m_progress"); break;
            case "ServerFlammable":
                if(!Convert.ToBoolean(Field(b,"m_onFire"))) return;
                state="onFire"; progress=Field(b,"m_fireStrength"); break;
            case "ServerConveyorStation":
                state=Label(Field(b,"m_conveyor","m_conveyanceDirectionXZ"));
                progress=Field(b,"m_conveyor","m_conveySpeed"); break;
            case "ServerAttachStation": state=Field(b,"m_item")==null?"empty":"occupied"; break;
            case "ServerMovingPlatformCosmeticDecisions": case "ServerFireHazard":
            case "ServerFireExtinguishSpray": case "ServerWashingStation":
            case "ServerPlateStation": case "ServerCookableContainer":
            case "ServerWorkstation": case "ServerPlateReturnStation": break;
            default: return;
        }
        r.stations.Add(new Station {contents=contents,kind=kind,name=b.gameObject.name,id=b.gameObject.GetInstanceID(),
            position=b.transform.position,state=state,progress=progress==null?-1:Convert.ToSingle(progress)});
    }
    static string ArrayJson(IEnumerable items) {
        var result=new StringBuilder("[");
        foreach(object item in items) {
            if(result.Length>1) result.Append(',');
            string json=JsonUtility.ToJson(item);
            Station station=item as Station;
            if(station!=null && station.contents!=null)
                json=json.Substring(0,json.Length-1)+",\"contents\":"+ArrayJson(station.contents)+"}";
            result.Append(json);
        }
        return result.Append(']').ToString();
    }
    void Publish(Report r) {
        var all=r.stations;
        r.pages=Math.Max(1,(all.Count+79)/80);
        for(r.page=0;r.page<r.pages;r.page++) {
            int start=r.page*80;
            r.stations=all.GetRange(start,Math.Min(80,all.Count-start));
            string header=JsonUtility.ToJson(r);
            string data=header.Substring(0,header.Length-1)+",\"orders\":"+ArrayJson(r.orders)+",\"stations\":"+ArrayJson(r.stations)+"}";
            byte[] bytes=Encoding.UTF8.GetBytes(data);
            if(bytes.Length<=65507) try { extra.Send(bytes,bytes.Length); } catch(SocketException) {}
        }
    }
}
