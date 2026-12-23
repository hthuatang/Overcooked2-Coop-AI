using System;
using System.Collections.Generic;
using System.Net;
using System.Net.Sockets;
using System.Text;
using BepInEx;
using UnityEngine;
using UnityEngine.SceneManagement;

[BepInPlugin("local.oc2.stateprobe", "OC2 State Probe", "0.2.4")]
public sealed partial class StateProbe : BaseUnityPlugin
{
    private static readonly HashSet<string> ObservedTypes = new HashSet<string> {
        "ServerChefSynchroniser", "ServerCarryableItem",
        "ServerIngredientContainer", "ServerWorkstation", "ServerCookableIngredient"
    };
    private UdpClient socket;
    private float nextSample;
    private int sequence;

    [Serializable]
    public sealed class Entry
    {
        public string kind, name, parent;
        public int id, parentId;
        public Vector3 position, forward;
    }

    [Serializable]
    public sealed class Snapshot
    {
        public int sequence;
        public string scene;
    }

    private void Awake()
    {
        socket = new UdpClient(AddressFamily.InterNetwork);
        socket.Connect(IPAddress.Loopback, 38192);
        fast.Connect(IPAddress.Loopback,38194);
        extra.Connect(IPAddress.Loopback, 38193);
        Logger.LogInfo("Local state probe ready on UDP 127.0.0.1:38192");
    }

    private void Update()
    {
        if (Time.unscaledTime < nextSample)
            return;
        nextSample = Time.unscaledTime + 0.5f;
        var snapshot = new Snapshot { sequence = ++sequence, scene = SceneManager.GetActiveScene().name };
        var entries = new List<Entry>();
        var report = new Report { sequence = sequence, scene = snapshot.scene };
        controls.Clear();
        highlights.Clear();
        foreach (var behaviour in FindObjectsOfType<MonoBehaviour>())
        {
            if (!behaviour)
                continue;
            string kind = behaviour.GetType().Name;
            if(kind=="PlayerControls") controls.Add(behaviour);
            if(kind=="ClientAnticipateInteractionHighlight") highlights.Add(behaviour);
            try { Inspect(report, behaviour, kind); } catch (Exception) { report.errors++; }
            if (!ObservedTypes.Contains(kind))
                continue;
            var transform = behaviour.transform;
            var parent = transform.parent;
            entries.Add(new Entry {
                kind = kind, name = behaviour.gameObject.name,
                id = behaviour.gameObject.GetInstanceID(),
                parent = parent ? parent.gameObject.name : "",
                parentId = parent ? parent.gameObject.GetInstanceID() : 0,
                position = transform.position, forward = transform.forward
            });
        }
        try { Survey(report,entries); } catch(Exception ex) { if(sequence%60==1) Logger.LogWarning(ex.Message); }
        try { Publish(report); } catch (Exception ex) { if(sequence % 60 == 1) Logger.LogWarning(ex.Message); }
        string header = JsonUtility.ToJson(snapshot);
        var json = new StringBuilder(header.Substring(0, header.Length - 1));
        json.Append(",\"objects\":[");
        for (int i = 0; i < entries.Count; i++)
        {
            if (i > 0) json.Append(',');
            json.Append(JsonUtility.ToJson(entries[i]));
        }
        json.Append("]}");
        byte[] packet = Encoding.UTF8.GetBytes(json.ToString());
        if (packet.Length > 65507)
            return;
        try { socket.Send(packet, packet.Length); }
        catch (SocketException) { /* The local listener may be closed. */ }
    }

    private void OnDestroy()
    {
        fast.Close();
        extra.Close();
        if (socket != null)
            socket.Close();
    }
}
