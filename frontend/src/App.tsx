import { RouterProvider } from "react-router-dom";
import { AuthSessionProvider } from "@/app/AuthSessionContext";
import { ToastProvider } from "@/components/ui";
import { router } from "@/app/router";

export function App() {
  return (
    <AuthSessionProvider>
      <ToastProvider>
        <RouterProvider router={router} />
      </ToastProvider>
    </AuthSessionProvider>
  );
}

export default App;
