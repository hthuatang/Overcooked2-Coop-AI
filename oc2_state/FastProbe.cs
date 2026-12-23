using System;
using System.Collections.Generic;
using System.Net.Sockets;
using System.Reflection;
using System.Text;
using UnityEngine;
using UnityEngine.SceneManagement;

public sealed partial class StateProbe {
    readonly UdpClient fast = new UdpClient(AddressFamily.InterNetwork);
    readonly List<MonoBehaviour> controls = new List<MonoBehaviour>();
    readonly List<MonoBehaviour> highlights = new List<MonoBehaviour>();
    float nextFast;
    int tick;
    FieldInfo highlightCount;

    [Serializable] public class FocusEntry {
        public string name;
        public Vector3 position, forward;
        public int id, pickup, original, placement, interact, grid;
        public bool available;
    }
    [Serializable] public class Lit {
        public int id, count;
        public string name;
        public Vector3 position;
    }
    [Serializable] public class Pulse {
        public int tick, sequence, errors;
        public string scene, version="0.2.3";
        public float seconds;
    }
    static int TargetId(object value) {
        var obj=value as GameObject;
        var component=value as Component;
        if(component) obj=component.gameObject;
        return obj ? obj.GetInstanceID() : 0;
    }
    void LateUpdate() {
        float now=Time.unscaledTime;
        if(now<nextFast) return;
        nextFast=now+.05f;
        try {
            var header=new Pulse {tick=++tick, sequence=sequence, seconds=now,scene=SceneManager.GetActiveScene().name};
            var players=new List<FocusEntry>();
            var lit=new List<Lit>();
            foreach(var c in controls) {
                if(!c || !c.gameObject.activeInHierarchy) continue;
                object targets=Field(c,"m_interactionObjects");
                players.Add(new FocusEntry {
                    id=TargetId(c),name=c.gameObject.name,position=c.transform.position,
                    forward=c.transform.forward,available=targets!=null,
                    pickup=TargetId(Field(targets,"m_iHandlePickup")),
                    original=TargetId(Field(targets,"m_TheOriginalHandlePickup")),
                    placement=TargetId(Field(targets,"m_iHandlePlacement")),
                    interact=TargetId(Field(targets,"m_interactable")),
                    grid=TargetId(Field(targets,"m_gridLocation"))
                });
            }
            foreach(var h in highlights) {
                if(!h || !h.gameObject.activeInHierarchy) continue;
                if(highlightCount==null) highlightCount=h.GetType().GetField("m_highlightCount",
                    BindingFlags.Instance|BindingFlags.NonPublic|BindingFlags.Public);
                if(highlightCount==null) { header.errors++; break; }
                int n=(int)highlightCount.GetValue(h);
                if(n>0) lit.Add(new Lit {id=TargetId(h),name=h.gameObject.name,count=n,position=h.transform.position});
            }
            string json=JsonUtility.ToJson(header);
            json=json.Substring(0,json.Length-1)+",\"players\":"+ArrayJson(players)+",\"highlights\":"+ArrayJson(lit)+"}";
            byte[] bytes=Encoding.UTF8.GetBytes(json);
            if(bytes.Length<=65507) fast.Send(bytes,bytes.Length);
        } catch(SocketException) {}
        catch(Exception ex) { if(tick%100==1) Logger.LogWarning(ex.Message); }
    }
}
