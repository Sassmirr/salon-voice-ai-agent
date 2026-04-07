import React, { createContext, useContext, useEffect, useState } from "react";
import { 
  onAuthStateChanged, 
  signInWithEmailAndPassword, 
  createUserWithEmailAndPassword, 
  signOut,
  onIdTokenChanged
} from "firebase/auth";
import { auth } from "../firebase/firebase";

const AuthContext = createContext();

export const useAuth = () => useContext(AuthContext);

export const AuthProvider = ({ children }) => {
  const [user, setUser] = useState(null);
  const [loading, setLoading] = useState(true);
  const [token, setToken] = useState(null);

  useEffect(() => {
    if (!auth) {
      setLoading(false);
      return;
    }
    
    // Listen for auth state changes
    const unsubscribeAuth = onAuthStateChanged(auth, (user) => {
      setUser(user);
    });

    // Listen for ID token changes (helps with auto-refresh)
    const unsubscribeToken = onIdTokenChanged(auth, async (user) => {
      if (user) {
        const idToken = await user.getIdToken();
        setToken(idToken);
        // Store in localStorage for axios interceptor backup
        localStorage.setItem("fb_token", idToken);
      } else {
        setToken(null);
        localStorage.removeItem("fb_token");
      }
      setLoading(false);
    });

    return () => {
      unsubscribeAuth();
      unsubscribeToken();
    };
  }, []);

  const signup = (email, password) => {
    return createUserWithEmailAndPassword(auth, email, password);
  };

  const login = (email, password) => {
    return signInWithEmailAndPassword(auth, email, password);
  };

  const logout = () => {
    return signOut(auth);
  };

  const value = {
    user,
    token,
    signup,
    login,
    logout,
    loading
  };

  return (
    <AuthContext.Provider value={value}>
      {!auth ? (
        <div className="flex h-screen w-full items-center justify-center bg-background p-6">
          <div className="max-w-md w-full p-8 rounded-2xl bg-card border border-amber-500/20 shadow-xl text-center">
            <div className="inline-flex items-center justify-center p-3 bg-amber-500/10 rounded-xl mb-6">
              <span className="text-2xl">⚠️</span>
            </div>
            <h2 className="text-2xl font-bold tracking-tight text-foreground mb-4">Setup Required</h2>
            <p className="text-muted-foreground mb-6 leading-relaxed">
              Firebase configuration is missing. Please add your credentials to the <strong>frontend/.env</strong> file and restart the dev server.
            </p>
            <div className="space-y-2 text-left bg-muted/50 p-4 rounded-lg font-mono text-[10px] text-muted-foreground whitespace-pre overflow-x-auto">
              VITE_FIREBASE_API_KEY=your_key...
              VITE_FIREBASE_PROJECT_ID=your_id...
            </div>
          </div>
        </div>
      ) : loading ? (
        <div className="flex h-screen w-full items-center justify-center bg-background">
          <div className="flex flex-col items-center gap-4">
            <div className="h-10 w-10 animate-spin rounded-full border-4 border-primary border-t-transparent"></div>
            <p className="text-sm text-muted-foreground animate-pulse">Initializing Security...</p>
          </div>
        </div>
      ) : (
        children
      )}
    </AuthContext.Provider>
  );
};
