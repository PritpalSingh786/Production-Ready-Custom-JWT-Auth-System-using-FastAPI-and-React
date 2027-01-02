import { useEffect, useState } from "react";
import { io } from "socket.io-client";
import { useDispatch, useSelector } from "react-redux";
import { useNavigate } from "react-router-dom";
import {
  logoutSuccess,
  setWebSocket,
  setSessionNotice,
} from "../features/auth/authSlice";

export default function useSocketIO(enabled = true) {
  const dispatch = useDispatch();
  const navigate = useNavigate();
  const { accessToken, deviceId, isAuthenticated } = useSelector(
    (state) => state.auth
  );
  const [connectionStatus, setConnectionStatus] = useState("disconnected");

  useEffect(() => {
    if (!enabled || !isAuthenticated || !accessToken || !deviceId) {
      setConnectionStatus("disconnected");
      return undefined;
    }

    setConnectionStatus("connecting");

    // Keep the Socket.IO default transport negotiation: polling first, then
    // upgrade to WebSocket. This works through both Vite and nginx proxies.
    const socket = io(window.location.origin, {
      path: "/ws/auth/",
      auth: { token: accessToken },
      reconnection: true,
      reconnectionAttempts: 8,
      reconnectionDelay: 1000,
      reconnectionDelayMax: 5000,
      timeout: 15000,
    });

    const onConnect = () => {
      console.info("Socket.IO connected:", socket.id);
      setConnectionStatus("connected");
      window.dispatchEvent(new Event("socket_connected"));
    };

    const onConnectError = (error) => {
      console.error("Socket.IO connection error:", error.message);
      setConnectionStatus(socket.active ? "reconnecting" : "unavailable");
    };

    const onDisconnect = (reason) => {
      setConnectionStatus(
        reason === "io client disconnect" ? "disconnected" : "reconnecting"
      );
    };

    const onReconnectFailed = () => setConnectionStatus("unavailable");

    const onRemoteLogout = (data) => {
      if (data?.type !== "LOGOUT") return;

      socket.disconnect();
      dispatch(logoutSuccess());
      dispatch(
        setSessionNotice(
          data.message ||
            "Your account was signed out from another session. Please sign in again."
        )
      );
      navigate("/login", { replace: true });
    };

    socket.on("connect", onConnect);
    socket.on("connect_error", onConnectError);
    socket.on("disconnect", onDisconnect);
    socket.io.on("reconnect_failed", onReconnectFailed);
    socket.on("logout_notification", onRemoteLogout);

    socket.on("analysis_progress", (detail) =>
      window.dispatchEvent(new CustomEvent("analysis_progress", { detail }))
    );

    dispatch(setWebSocket(socket));

    return () => {
      socket.off("connect", onConnect);
      socket.off("connect_error", onConnectError);
      socket.off("disconnect", onDisconnect);
      socket.io.off("reconnect_failed", onReconnectFailed);
      socket.off("logout_notification", onRemoteLogout);
      socket.disconnect();
      dispatch(setWebSocket(null));
    };
  }, [enabled, isAuthenticated, accessToken, deviceId, dispatch, navigate]);

  return { isConnected: connectionStatus === "connected", connectionStatus };
}
