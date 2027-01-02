import { configureStore } from "@reduxjs/toolkit";
import authReducer from "../features/auth/authSlice";
import analysisReducer from "../features/analysis/analysisSlice";

export const store = configureStore({
  reducer: {
    auth: authReducer,
    analysis: analysisReducer,
  },
});
