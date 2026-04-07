import { useState, useRef, useEffect } from "react";
import { User, LogOut, Settings } from "lucide-react";
import toast from "react-hot-toast";
import { useAuth } from "../../context/AuthContext";
import { useNavigate } from "react-router-dom";

const Navbar = () => {
  const [isDropdownOpen, setIsDropdownOpen] = useState(false);
  const dropdownRef = useRef(null);
  const { logout } = useAuth();
  const navigate = useNavigate();

  // Close dropdown on outside click
  useEffect(() => {
    const handleClickOutside = (event) => {
      if (dropdownRef.current && !dropdownRef.current.contains(event.target)) {
        setIsDropdownOpen(false);
      }
    };
    document.addEventListener("mousedown", handleClickOutside);
    return () => document.removeEventListener("mousedown", handleClickOutside);
  }, []);

  const handleLogout = async () => {
    try {
      await logout();
      toast.success("Logged out successfully");
      setIsDropdownOpen(false);
      navigate("/login");
    } catch (error) {
      toast.error("Failed to logout");
    }
  };

  return (
    <header className="sticky top-0 z-30 flex h-16 shrink-0 items-center gap-4 border-b bg-card px-6 shadow-sm">
      <div className="flex flex-1 items-center justify-between">
        <div className="flex items-center gap-2 font-semibold md:hidden">
          <span className="text-lg">Salon AI</span>
        </div>
        <div className="ml-auto flex items-center gap-4 relative" ref={dropdownRef}>
          <button 
            onClick={() => setIsDropdownOpen(!isDropdownOpen)}
            className="flex h-9 w-9 items-center justify-center rounded-full bg-secondary text-secondary-foreground hover:bg-secondary/80 transition-colors"
          >
            <User className="h-5 w-5" />
            <span className="sr-only">Toggle user menu</span>
          </button>
          
          {isDropdownOpen && (
            <div className="absolute right-0 top-12 mt-2 w-48 rounded-md bg-card shadow-lg ring-1 ring-black ring-opacity-5 border z-50">
              <div className="py-1">
                <button 
                  onClick={() => { setIsDropdownOpen(false); toast.success("Navigating to Profile..."); }}
                  className="flex w-full items-center px-4 py-2 text-sm text-foreground hover:bg-muted transition-colors"
                >
                  <Settings className="mr-2 h-4 w-4" /> Profile
                </button>
                <button 
                  onClick={handleLogout}
                  className="flex w-full items-center px-4 py-2 text-sm text-destructive hover:bg-destructive/10 transition-colors"
                >
                  <LogOut className="mr-2 h-4 w-4" /> Logout
                </button>
              </div>
            </div>
          )}
        </div>
      </div>
    </header>
  );
};

export default Navbar;
