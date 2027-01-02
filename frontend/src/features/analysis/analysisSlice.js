import { createAsyncThunk, createSlice } from "@reduxjs/toolkit";
import api from "../../app/api";

const base = { baseURL: "/api/analyses" };
const thunk = (name, run) =>
  createAsyncThunk(`analysis/${name}`, async (arg, { rejectWithValue }) => {
    try {
      return await run(arg);
    } catch (e) {
      const detail = e.response?.data?.detail;
      return rejectWithValue(typeof detail === "string" ? detail : "Request failed");
    }
  });

export const fetchHistory = thunk("history", async () => (await api.get("", base)).data);
export const fetchGlobal = thunk("global", async () => (await api.get("/global", base)).data);
export const openAnalysis = thunk("open", async (id) => (await api.get(`/${id}`, base)).data);
export const startAnalysis = thunk("start", async (username) => (await api.post("", { username }, base)).data);
export const removeAnalysis = thunk("remove", async (id) => { await api.delete(`/${id}`, base); return id; });

const initialState = { items: [], selected: null, overall: null, error: null };

const slice = createSlice({
  name: "analysis",
  initialState,
  reducers: {
    progress(state, { payload }) {
      const item = state.items.find((i) => i.profile_id === payload.profile_id);
      if (item) Object.assign(item, payload);
    },
  },
  extraReducers: (b) => {
    b.addCase("auth/logoutSuccess", () => initialState)
      .addCase(fetchHistory.fulfilled, (s, a) => { s.items = a.payload; })
      .addCase(fetchGlobal.fulfilled, (s, a) => { s.overall = a.payload; })
      .addCase(openAnalysis.fulfilled, (s, a) => { s.selected = a.payload; })
      .addCase(startAnalysis.fulfilled, (s, a) => {
        s.error = null;
        s.items = [a.payload, ...s.items.filter((i) => i.id !== a.payload.id)];
      })
      .addCase(removeAnalysis.fulfilled, (s, a) => {
        s.items = s.items.filter((i) => i.id !== a.payload);
        if (s.selected?.id === a.payload) s.selected = null;
      })
      .addMatcher((a) => a.type.startsWith("analysis/") && a.type.endsWith("/rejected"), (s, a) => { s.error = a.payload; });
  },
});

export const { progress } = slice.actions;
export default slice.reducer;
