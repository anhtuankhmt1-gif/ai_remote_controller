const crypto = require("crypto");
const WebSocket = require("ws");

const PORT = Number(process.env.PORT || 8080);
const wss = new WebSocket.Server({ port: PORT });

const sessions = new Map();

function sendJson(ws, payload) {
  if (ws && ws.readyState === WebSocket.OPEN) {
    ws.send(JSON.stringify(payload));
  }
}

function generateNumericId() {
  return String(crypto.randomInt(100000000, 999999999));
}

function generateTempPassword() {
  return crypto.randomBytes(3).toString("hex");
}

wss.on("connection", (ws) => {
  let boundDeviceId = null;
  let role = null;
  let controllerId = null;

  ws.on("message", (raw) => {
    let msg;
    try {
      msg = JSON.parse(raw.toString());
    } catch {
      return sendJson(ws, { type: "error", message: "Invalid JSON payload" });
    }

    if (msg.type === "register_host") {
      const requestedId = String(msg.deviceId || "").trim();
      const deviceId = /^\d{9}$/.test(requestedId) ? requestedId : generateNumericId();
      const fixedPassword = String(msg.fixedPassword || "").trim();
      const tempPassword = String(msg.tempPassword || generateTempPassword()).trim();
      const requireApproval = Boolean(msg.requireApproval);

      const existing = sessions.get(deviceId);
      const controllers = existing ? existing.controllers : new Map();
      const pendingApprovals = existing ? existing.pendingApprovals : new Map();

      sessions.set(deviceId, {
        hostWs: ws,
        tempPassword,
        fixedPassword,
        requireApproval,
        controllers,
        pendingApprovals,
      });

      boundDeviceId = deviceId;
      role = "host";
      sendJson(ws, {
        type: "registered",
        deviceId,
        tempPassword,
        fixedPasswordConfigured: Boolean(fixedPassword),
        requireApproval,
      });
      return;
    }

    if (msg.type === "join_controller") {
      const targetId = String(msg.deviceId || "").trim();
      const password = String(msg.password || "").trim();
      const session = sessions.get(targetId);

      if (!session || !session.hostWs) {
        return sendJson(ws, { type: "auth_failed", message: "ID thiết bị không tồn tại hoặc máy đích đang ngoại tuyến" });
      }

      const validPassword =
        (password && session.tempPassword && password === session.tempPassword) ||
        (password && session.fixedPassword && password === session.fixedPassword);

      boundDeviceId = targetId;
      role = "controller";
      controllerId = crypto.randomUUID().slice(0, 8);

      if (validPassword && !session.requireApproval) {
        session.controllers.set(controllerId, { ws, approved: true });
        sendJson(ws, { type: "joined", deviceId: targetId, controllerId, authMode: "password" });
        sendJson(session.hostWs, { type: "controller_connected", controllerId, count: session.controllers.size });
        return;
      }

      const requestId = crypto.randomUUID().slice(0, 8);
      session.pendingApprovals.set(requestId, {
        ws,
        controllerId,
        label: String(msg.deviceName || "Thiết bị điều khiển"),
      });
      sendJson(ws, { type: "approval_pending", requestId, message: "Đang chờ máy đích duyệt kết nối..." });
      sendJson(session.hostWs, {
        type: "connection_request",
        requestId,
        controllerId,
        deviceName: String(msg.deviceName || "Thiết bị điều khiển"),
        passwordProvided: Boolean(password),
      });
      return;
    }

    if (msg.type === "approve_connection") {
      if (role !== "host" || !boundDeviceId || !sessions.has(boundDeviceId)) return;
      const session = sessions.get(boundDeviceId);
      const reqItem = session.pendingApprovals.get(msg.requestId);
      if (!reqItem) return;
      session.pendingApprovals.delete(msg.requestId);

      if (msg.approve) {
        session.controllers.set(reqItem.controllerId, { ws: reqItem.ws, approved: true });
        sendJson(reqItem.ws, { type: "joined", deviceId: boundDeviceId, controllerId: reqItem.controllerId, authMode: "approved" });
        sendJson(session.hostWs, { type: "controller_connected", controllerId: reqItem.controllerId, count: session.controllers.size });
      } else {
        sendJson(reqItem.ws, { type: "connection_rejected", message: "Máy đích đã từ chối kết nối" });
      }
      return;
    }

    if (!boundDeviceId || !sessions.has(boundDeviceId)) {
      return sendJson(ws, { type: "error", message: "Session not bound" });
    }

    const session = sessions.get(boundDeviceId);
    if (role === "controller") {
      const ctrl = controllerId ? session.controllers.get(controllerId) : null;
      if (!ctrl || !ctrl.approved || !session.hostWs) {
        return sendJson(ws, { type: "error", message: "Chưa được cấp quyền điều khiển" });
      }
      sendJson(session.hostWs, { ...msg, from: "controller", controllerId, timestamp: Date.now() });
    } else if (role === "host") {
      for (const [, ctrl] of session.controllers.entries()) {
        if (ctrl.approved) {
          sendJson(ctrl.ws, { ...msg, from: "host", timestamp: Date.now() });
        }
      }
    }
  });

  ws.on("close", () => {
    if (!boundDeviceId || !sessions.has(boundDeviceId)) return;
    const session = sessions.get(boundDeviceId);
    if (role === "host") {
      for (const [, ctrl] of session.controllers.entries()) {
        sendJson(ctrl.ws, { type: "host_disconnected" });
      }
      sessions.delete(boundDeviceId);
    } else if (role === "controller" && controllerId) {
      session.controllers.delete(controllerId);
    }
  });
});

console.log(`Relay server running on ws://0.0.0.0:${PORT}`);
