
# Wireshark Evidence

Everything runs on localhost, so every packet between devices crosses the loopback interface. On Windows with Npcap, select the Npcap loopback capture interface.

The two captures are:

| File | Shows |
|---|---|
| `core.pcapng` | One probe from host1 to host2 and its echo back, hop by hop |
| `trackb-retransmission.pcapng` | A Track B transfer where DATA 3 is dropped once and retransmitted |

The matching device logs are copied next to each capture (`core-logs/`, `trackb-logs/`), so every frame can be matched to a log line.

## How to Capture

### Install Wireshark

Install [Wireshark for Windows](https://www.wireshark.org/download.html) and Npcap with loopback capture support. Open Wireshark and select **Adapter for loopback traffic capture** (the name may vary by version).

Run all commands from the `eps-mini-internet` project folder with the virtual environment activated.

Before starting a capture, enter this capture filter in Wireshark:

```text
udp and (port 5001 or port 5002 or portrange 5101-5104)
```

### Capture A: One Probe and Its Echo

1. In Terminal 1, start the network:

   ```powershell
   python -m scripts.demo_net --run-id wireshark-core --replace
   ```

2. Start capturing on the loopback interface in Wireshark.

3. In Terminal 2, send one probe:

   ```powershell
   python -m src.host --name host1 --probe host2 --count 1 --run-id wireshark-core
   ```

4. Stop capturing and save the file as `results/wireshark/core.pcapng`.

5. Stop Terminal 1 with Ctrl+C.

6. Copy the network logs:

   ```powershell
   Copy-Item "logs/wireshark-core" "results/wireshark/core-logs" -Recurse
   ```

**Recorded results:**

- Probes answered: 1/1
- Round-trip time: 8.082 ms
- Captured UDP packets: 8
- Capture file size: 2,096 bytes
- Status: Successful

All eight packets and their frame numbers were verified in Wireshark.

### Capture B: Track B Retransmission

1. In Terminal 1, start the network with a rule that drops DATA message 3 once:

   ```powershell
   python -m scripts.demo_net --run-id wireshark-trackb --replace --drop-rule "routerB:type=DATA,message_id=sw-ws-3"
   ```

2. Start a new capture on the loopback interface in Wireshark.

3. In Terminal 2, send five Stop-and-Wait DATA messages:

   ```powershell
   python -m src.reliable send --name host1 --to host2 --count 5 --transfer-id ws --run-id wireshark-trackb
   ```

4. Stop capturing and save the file as `results/wireshark/trackb-retransmission.pcapng`.

5. Stop Terminal 1 with Ctrl+C.

6. Copy the logs:

   ```powershell
   Copy-Item "logs/wireshark-trackb" "results/wireshark/trackb-logs" -Recurse
   ```

**Recorded results:**

- Messages acknowledged: 5/5
- Forced drops: 1
- Retransmissions: 1
- ACK timeout: 0.5 seconds
- Capture file size: 8,304 bytes
- Status: Successful

The packet trace confirms that routerB dropped the first DATA 3 attempt. Host1 retransmitted the message after the timeout, host2 successfully delivered it, and ACK 3 returned to host1.

Frames 17–26 were verified in Wireshark.

### Reading a Capture

To display only project traffic, enter this display filter in Wireshark:

```text
udp.port == 5001 || udp.port == 5002 || udp.port == 5101 || udp.port == 5102 || udp.port == 5103 || udp.port == 5104
```

To display only traffic associated with DATA message 3:

```text
frame contains "sw-ws-3"
```

To inspect packet fields, select a UDP frame and examine its payload as text. The UDP payload is JSON and includes a CRC32 `checksum` field.

The UDP source and destination ports represent communication between neighboring processes, while the JSON `src` and `dst` fields represent the virtual endpoints.

Frame numbers correspond to the **No.** column in Wireshark.

To trace DATA message 3 using the application logs:

```powershell
python -m scripts.trace results/wireshark/trackb-logs 3
```

## Write-Up

### UDP Port Mapping

Every device runs as a separate Python process with its own UDP socket on `127.0.0.1`.

The source UDP port identifies the sending process, while the destination UDP port identifies the next receiving process.

| Device | Virtual address | UDP port |
|---|---|---|
| host1 | `host1` | 5001 |
| host2 | `host2` | 5002 |
| routerA | `routerA` | 5101 |
| routerB | `routerB` | 5102 |
| routerC | `routerC` | 5103 |
| routerD | `routerD` | 5104 |

The UDP ports change at each hop, while the virtual source and destination remain the same from end to end.

UDP provides the underlying communication between local processes. Our code implements the virtual network, including packet formatting, addressing, forwarding, reliability, and error detection.

### Custom Packet Format

Each transmitted UDP payload contains a UTF-8 JSON object no larger than 1,200 bytes.

The application constructs packets using six required fields. During encoding, a seventh field, `checksum`, is added.

Example PROBE packet:

```json
{
  "checksum": 3197682854,
  "dst": "host2",
  "hop_limit": 16,
  "message_id": "host1-3622e93a-1",
  "payload": "probe-0001",
  "src": "host1",
  "type": "PROBE"
}
```

| Field | Description |
|---|---|
| `src` | Virtual address of the original sender |
| `dst` | Virtual address of the intended destination |
| `hop_limit` | Maximum remaining number of forwarding hops |
| `type` | Packet type: PROBE, ECHO, DATA, or ACK |
| `message_id` | Unique identifier used to match messages and responses |
| `payload` | Application message content |
| `checksum` | CRC32 checksum used to detect packet corruption |

The checksum is calculated over the six application fields using a consistent, sorted-key JSON representation.

Receivers validate the checksum before accepting a packet. When a router decreases the hop limit, it recalculates the checksum before forwarding.

Corrupted packets with mismatched checksums are rejected. CRC32 detects accidental corruption but does not provide encryption or authentication.

Example DATA packet:

```json
{
  "checksum": 2356488920,
  "dst": "host2",
  "hop_limit": 16,
  "message_id": "sw-ws-3",
  "payload": "data-0003",
  "src": "host1",
  "type": "DATA"
}
```

Example ACK packet:

```json
{
  "checksum": 1916937611,
  "dst": "host1",
  "hop_limit": 16,
  "message_id": "sw-ws-3",
  "payload": "",
  "src": "host2",
  "type": "ACK"
}
```

These examples use valid CRC32 values. The actual probe message ID and corresponding checksum vary between runs.

### Capture A: Request and Response Path

The first capture demonstrates successful communication between host1 and host2 through three routers.

The PROBE travels through routerA, routerB, and routerD. The ECHO returns through the same routers in reverse order.

Each row represents one UDP datagram recorded in Wireshark.

| Frame | UDP ports | Packet route | Type | Hop limit |
|---|---|---|---|---|
| 1 | 5001 → 5101 | host1 → routerA | PROBE | 16 |
| 2 | 5101 → 5102 | routerA → routerB | PROBE | 15 |
| 3 | 5102 → 5104 | routerB → routerD | PROBE | 14 |
| 4 | 5104 → 5002 | routerD → host2 | PROBE | 13 |
| 5 | 5002 → 5104 | host2 → routerD | ECHO | 16 |
| 6 | 5104 → 5102 | routerD → routerB | ECHO | 15 |
| 7 | 5102 → 5101 | routerB → routerA | ECHO | 14 |
| 8 | 5101 → 5001 | routerA → host1 | ECHO | 13 |

**Interpretation:**

The capture confirms that the PROBE traveled from host1 through routerA, routerB, and routerD before reaching host2 (frames 1–4).

Host2 returned an ECHO along the reverse path (frames 5–8).

All eight packets were captured successfully, and the application reported 1/1 probes answered with a round-trip time of 8.082 ms.

The hop limit decreased from 16 to 13 as each packet traveled through three routers. This confirms that routers correctly updated the packet header during forwarding.

### Capture B: Packet Loss and Retransmission

The second capture demonstrates Stop-and-Wait reliable transfer when a packet is deliberately dropped.

Messages 1, 2, 4, and 5 follow the normal request/acknowledgment path.

For DATA message 3, routerB deliberately drops the first attempt. The sender waits for an acknowledgment and retransmits after its timeout.

The following frame numbers were verified in Wireshark.

| Frame | UDP ports | Packet route | Event |
|---|---|---|---|
| 17 | 5001 → 5101 | host1 → routerA | Original DATA 3 sent |
| 18 | 5101 → 5102 | routerA → routerB | Original DATA 3 forwarded |
| Not captured | No UDP datagram | routerB → routerD | DATA 3 deliberately dropped |
| Not captured | No UDP datagram | host1 | ACK timeout and retransmission |
| 19 | 5001 → 5101 | host1 → routerA | DATA 3 retransmitted |
| 20 | 5101 → 5102 | routerA → routerB | Retransmitted DATA 3 forwarded |
| 21 | 5102 → 5104 | routerB → routerD | Retransmitted DATA 3 forwarded |
| 22 | 5104 → 5002 | routerD → host2 | DATA 3 delivered |
| 23 | 5002 → 5104 | host2 → routerD | ACK 3 sent |
| 24 | 5104 → 5102 | routerD → routerB | ACK 3 forwarded |
| 25 | 5102 → 5101 | routerB → routerA | ACK 3 forwarded |
| 26 | 5101 → 5001 | routerA → host1 | ACK 3 received |

**Interpretation:**

The initial DATA message 3 traveled from host1 to routerB (frames 17–18), where routerB intentionally dropped it.

After approximately 500 ms without an acknowledgment, host1 retransmitted the message (frames 19–22), which successfully reached host2.

Host2 returned ACK 3 through the routers (frames 23–26).

The initial transmission occurred at 0.100438900 seconds, and the retransmission began at 0.604144200 seconds.

The interval between the two attempts was approximately **503.705 ms**, consistent with the configured 500 ms timeout.

The router logs confirm the forced drop, which does not appear as a separate Wireshark packet.

This demonstrates that the Stop-and-Wait protocol can recover from a lost DATA packet through timeouts, retransmissions, and acknowledgments.

### What Wireshark Cannot Show

Wireshark records packets transmitted through UDP sockets. A packet dropped by the virtual router before transmission does not appear as a separate packet in the capture.

This applies to:

- Forced packet drops
- Random packet loss
- Hop-limit expiration
- Invalid forwarding decisions

In Capture B, the original DATA 3 packet reaches routerB in frame 18, but there is no corresponding transmission from routerB to routerD for that attempt.

The router log records this event as `drop_forced`.

Similarly, host1's logs record the acknowledgment timeout and retransmission.

Wireshark and the application logs therefore provide complementary evidence. The capture shows actual UDP transmissions, while the logs explain internal forwarding decisions, packet drops, and timeout events.

## Summary

Both packet captures demonstrate the expected behavior of the custom mini-internet.

| Verification | Result |
|---|---|
| PROBE reaches host2 | PASS |
| ECHO returns to host1 | PASS |
| Packet forwarding across three routers | PASS |
| Hop-limit updates | PASS |
| Forced DATA packet drop | PASS |
| Sender timeout and retransmission | PASS |
| Retransmitted DATA delivered | PASS |
| ACK returned to sender | PASS |

The first capture confirms successful multi-hop communication. The second confirms reliable delivery despite an intentionally dropped DATA packet.

Together, the Wireshark captures and corresponding network logs demonstrate the custom network protocol operating over UDP.
