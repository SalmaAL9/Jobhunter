import { useEffect, useRef, useState, type FormEvent, type ReactNode } from "react";
import {
  Activity,
  ArrowRight,
  ArrowUpRight,
  Bell,
  BriefcaseBusiness,
  Building2,
  ChartNoAxesCombined,
  Check,
  ChevronLeft,
  ChevronRight,
  CircleHelp,
  ClipboardList,
  FileSearch,
  Gauge,
  LogOut,
  MapPin,
  Menu,
  Plus,
  RefreshCw,
  Search,
  Settings2,
  ShieldCheck,
  Sparkles,
  Users,
  X,
} from "lucide-react";
import {
  useMutation,
  useQuery,
  useQueryClient,
} from "@tanstack/react-query";
import {
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  Pie,
  PieChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import {
  Link,
  Navigate,
  NavLink,
  Route,
  Routes,
  useLocation,
  useNavigate,
} from "react-router-dom";
import {
  apiRequest,
  downloadCv,
  type Application,
  formatMoney,
  formatRole,
  getToken,
  login,
  logout,
  type ApiError,
  type CandidateProfile,
  type CandidateResult,
  type ExtractedCandidateProfile,
  type DashboardSummary,
  type MatchResult,
  type Offer,
  type OfferRefreshStatus,
  type Page,
  type Role,
  type User,
} from "./api";

type IconType = typeof Activity;

interface NavItem {
  label: string;
  path: string;
  icon: IconType;
  roles: Role[];
}

interface AppNotification {
  id: string;
  title: string;
  message: string;
  createdAt: string;
  href: string;
}

const ALL_ROLES: Role[] = ["candidate", "recruiter", "admin"];
const CANDIDATE_ROLES: Role[] = ["candidate"];
const RECRUITER_ROLES: Role[] = ["recruiter"];
const ADMIN_ROLES: Role[] = ["admin"];

const CITY_REGION_MAP: Record<string, string> = {
  Agadir: "Souss-Massa",
  "Al Hoceima": "Tanger-Tétouan-Al Hoceima",
  Aousserd: "Dakhla-Oued Ed-Dahab",
  Azilal: "Béni Mellal-Khénifra",
  "Béni Mellal": "Béni Mellal-Khénifra",
  Benslimane: "Casablanca-Settat",
  Berkane: "Oriental",
  Berrechid: "Casablanca-Settat",
  Boujdour: "Laâyoune-Sakia El Hamra",
  Boulemane: "Fès-Meknès",
  Casablanca: "Casablanca-Settat",
  Chefchaouen: "Tanger-Tétouan-Al Hoceima",
  Chichaoua: "Marrakech-Safi",
  Dakhla: "Dakhla-Oued Ed-Dahab",
  "El Jadida": "Casablanca-Settat",
  "El Kelaâ des Sraghna": "Marrakech-Safi",
  "Es-Semara": "Laâyoune-Sakia El Hamra",
  Errachidia: "Drâa-Tafilalet",
  Essaouira: "Marrakech-Safi",
  Fès: "Fès-Meknès",
  "Fquih Ben Salah": "Béni Mellal-Khénifra",
  Figuig: "Oriental",
  Guelmim: "Guelmim-Oued Noun",
  Guercif: "Oriental",
  Ifrane: "Fès-Meknès",
  Inezgane: "Souss-Massa",
  Jerada: "Oriental",
  Kénitra: "Rabat-Salé-Kénitra",
  Khémisset: "Rabat-Salé-Kénitra",
  Khénifra: "Béni Mellal-Khénifra",
  Khouribga: "Béni Mellal-Khénifra",
  "Laâyoune": "Laâyoune-Sakia El Hamra",
  Larache: "Tanger-Tétouan-Al Hoceima",
  Marrakech: "Marrakech-Safi",
  Meknès: "Fès-Meknès",
  Midelt: "Drâa-Tafilalet",
  Mohammedia: "Casablanca-Settat",
  Nador: "Oriental",
  Ouarzazate: "Drâa-Tafilalet",
  Ouezzane: "Tanger-Tétouan-Al Hoceima",
  Oujda: "Oriental",
  Rabat: "Rabat-Salé-Kénitra",
  Safi: "Marrakech-Safi",
  Salé: "Rabat-Salé-Kénitra",
  Sefrou: "Fès-Meknès",
  Settat: "Casablanca-Settat",
  "Sidi Ifni": "Guelmim-Oued Noun",
  "Sidi Kacem": "Rabat-Salé-Kénitra",
  "Sidi Slimane": "Rabat-Salé-Kénitra",
  Skhirat: "Rabat-Salé-Kénitra",
  "Tan-Tan": "Guelmim-Oued Noun",
  Tanger: "Tanger-Tétouan-Al Hoceima",
  Taroudant: "Souss-Massa",
  Taza: "Fès-Meknès",
  Tétouan: "Tanger-Tétouan-Al Hoceima",
  Tinghir: "Drâa-Tafilalet",
  Tiznit: "Souss-Massa",
  Youssoufia: "Marrakech-Safi",
  Zagora: "Drâa-Tafilalet",
};
const CITY_OPTIONS = Object.keys(CITY_REGION_MAP).sort((a, b) => a.localeCompare(b, "fr"));
const REGION_OPTIONS = [...new Set(Object.values(CITY_REGION_MAP))]
  .sort((a, b) => a.localeCompare(b, "fr"));

const NAV_ITEMS: NavItem[] = [
  { label: "Vue d’ensemble", path: "/", icon: Gauge, roles: ALL_ROLES },
  { label: "Offres d’emploi", path: "/offers", icon: BriefcaseBusiness, roles: ALL_ROLES },
  { label: "Mon profil", path: "/profile", icon: Users, roles: CANDIDATE_ROLES },
  { label: "Talents", path: "/talents", icon: FileSearch, roles: RECRUITER_ROLES },
  { label: "Mes offres & candidatures", path: "/recruiter", icon: ClipboardList, roles: RECRUITER_ROLES },
  { label: "Marché & tendances", path: "/analytics", icon: ChartNoAxesCombined, roles: ADMIN_ROLES },
  { label: "Administration", path: "/admin", icon: Settings2, roles: ADMIN_ROLES },
];

const PAGE_TITLES: Record<string, string> = {
  "/": "Vue d’ensemble",
  "/offers": "Explorer les offres",
  "/profile": "Mon profil candidat",
  "/talents": "Recherche de talents",
  "/recruiter": "Mes offres & candidatures",
  "/analytics": "Marché & tendances",
  "/admin": "Administration",
};

function initials(value: string): string {
  return value.trim().slice(0, 2).toUpperCase() || "JM";
}

function App() {
  const [user, setUser] = useState<User | null>(null);
  const [isReady, setIsReady] = useState(!getToken());
  const location = useLocation();

  const meQuery = useQuery({
    queryKey: ["auth", "me"],
    queryFn: () => apiRequest<User>("/api/v1/auth/me"),
    enabled: Boolean(getToken()),
    retry: false,
  });

  useEffect(() => {
    if (meQuery.isSuccess && meQuery.data) {
      setUser(meQuery.data);
      setIsReady(true);
    } else if (meQuery.isError) {
      logout();
      setIsReady(true);
    }
  }, [meQuery.data, meQuery.isError, meQuery.isSuccess]);

  if (!isReady) {
    return <LoadingPage label="Vérification de votre session…" />;
  }

  if (!user) {
    return <AuthPage onAuthenticated={setUser} />;
  }

  return (
    <AppShell user={user} onLogout={() => { logout(); setUser(null); }}>
      <Routes location={location}>
        <Route path="/" element={<HomePage user={user} />} />
        <Route path="/offers" element={<OffersPage user={user} />} />
        <Route path="/profile" element={user.role === "candidate" ? <ProfilePage user={user} /> : <Navigate to="/" replace />} />
        <Route path="/talents" element={RECRUITER_ROLES.includes(user.role) ? <TalentsPage /> : <Navigate to="/" replace />} />
        <Route path="/recruiter" element={user.role === "recruiter" ? <RecruiterPage /> : <Navigate to="/" replace />} />
        <Route path="/analytics" element={user.role === "admin" ? <AnalyticsPage /> : <Navigate to="/" replace />} />
        <Route path="/admin" element={user.role === "admin" ? <AdminPage /> : <Navigate to="/" replace />} />
        <Route path="*" element={<Navigate to="/" replace />} />
      </Routes>
    </AppShell>
  );
}

function AppShell({
  user,
  onLogout,
  children,
}: {
  user: User;
  onLogout: () => void;
  children: ReactNode;
}) {
  const location = useLocation();
  const navigate = useNavigate();
  const [mobileMenuOpen, setMobileMenuOpen] = useState(false);
  const [notificationsOpen, setNotificationsOpen] = useState(false);
  const [readNotificationIds, setReadNotificationIds] = useState<string[]>(() => {
    const stored = localStorage.getItem(`read-notifications-${user.id}`);
    return stored ? stored.split("|").filter(Boolean) : [];
  });
  const notificationPanelRef = useRef<HTMLDivElement>(null);
  const title = PAGE_TITLES[location.pathname] ?? "Souk Talents";
  const notificationsQuery = useQuery({
    queryKey: ["notifications", user.id],
    queryFn: () => apiRequest<Page<Application>>(
      user.role === "candidate"
        ? "/api/v1/candidates/me/applications"
        : "/api/v1/recruiter/applications",
    ),
    enabled: user.role !== "admin",
    refetchInterval: 30_000,
  });
  const notifications: AppNotification[] = (notificationsQuery.data?.items ?? []).map((application) => {
    const offerTitle = application.offer?.title ?? "une offre";
    return user.role === "candidate"
      ? {
          id: `${application.id}:${application.status}`,
          title: application.status === "received" ? "Candidature envoyée" : "Mise à jour de candidature",
          message: `Votre candidature pour « ${offerTitle} » est ${application.status === "received" ? "transmise" : application.status}.`,
          createdAt: application.created_at,
          href: "/",
        }
      : {
          id: `${application.id}:${application.status}`,
          title: "Nouvelle candidature reçue",
          message: `${application.candidate?.role || "Un candidat"} · ${offerTitle}`,
          createdAt: application.created_at,
          href: "/recruiter",
        };
  });
  const unreadNotifications = notifications.filter(
    (notification) => !readNotificationIds.includes(notification.id),
  );
  const displayedNotifications = [...notifications]
    .sort((left, right) => right.createdAt.localeCompare(left.createdAt))
    .slice(0, 10);

  useEffect(() => {
    function closeOnOutsideClick(event: PointerEvent) {
      if (!notificationPanelRef.current?.contains(event.target as Node)) {
        setNotificationsOpen(false);
      }
    }
    function closeOnEscape(event: KeyboardEvent) {
      if (event.key === "Escape") setNotificationsOpen(false);
    }
    document.addEventListener("pointerdown", closeOnOutsideClick);
    document.addEventListener("keydown", closeOnEscape);
    return () => {
      document.removeEventListener("pointerdown", closeOnOutsideClick);
      document.removeEventListener("keydown", closeOnEscape);
    };
  }, []);

  function markNotificationsRead(ids: string[]) {
    const next = [...new Set([...readNotificationIds, ...ids])];
    setReadNotificationIds(next);
    localStorage.setItem(`read-notifications-${user.id}`, next.join("|"));
  }

  const nav = (
    <div className="nav-list">
      {NAV_ITEMS.filter((item) => item.roles.includes(user.role)).map((item) => {
        const Icon = item.icon;
        return (
          <NavLink
            key={item.path}
            className={({ isActive }) => `nav-link${isActive ? " active" : ""}`}
            to={item.path}
            end={item.path === "/"}
            onClick={() => setMobileMenuOpen(false)}
          >
            <Icon size={16} strokeWidth={1.8} />
            <span>{item.label}</span>
          </NavLink>
        );
      })}
    </div>
  );

  return (
    <div className="app-shell">
      <aside className="sidebar">
        <Brand />
        <div className="nav-caption">Espace de travail</div>
        {nav}
        <div className="sidebar-bottom">
          <p className="sidebar-note">Les signaux du marché marocain, réunis au même endroit.</p>
          <div className="profile-mini">
            <div className="avatar">{initials(user.email)}</div>
            <div>
              <div className="profile-name">{user.email}</div>
              <div className="profile-role">{formatRole(user.role)}</div>
            </div>
          </div>
        </div>
      </aside>
      <div className="main-shell">
        <header className="topbar">
          <button
            className="icon-button mobile-menu"
            aria-label="Ouvrir le menu"
            onClick={() => setMobileMenuOpen((open) => !open)}
          >
            {mobileMenuOpen ? <X size={17} /> : <Menu size={17} />}
          </button>
          <div className="topbar-title">Souk Talents <span style={{ color: "#b4bec9", margin: "0 8px" }}>/</span> {title}</div>
          <div className="topbar-actions">
            <span className="badge green">{formatRole(user.role)}</span>
            <div className="notification-container" ref={notificationPanelRef}>
              <button
                className="icon-button alert-button"
                aria-label={`Notifications${unreadNotifications.length ? `, ${unreadNotifications.length} non lues` : ""}`}
                aria-expanded={notificationsOpen}
                aria-haspopup="dialog"
                onClick={() => setNotificationsOpen((open) => !open)}
              >
                <Bell size={16} />
                {unreadNotifications.length > 0 && <span className="alert-dot" />}
              </button>
              {notificationsOpen && (
                <section className="notification-panel" role="dialog" aria-label="Notifications">
                  <div className="notification-heading">
                    <div>
                      <h2>Notifications</h2>
                      <span>{unreadNotifications.length} non lue(s)</span>
                    </div>
                    {unreadNotifications.length > 0 && (
                      <button
                        className="btn-ghost"
                        onClick={() => markNotificationsRead(unreadNotifications.map(({ id }) => id))}
                      >
                        Tout marquer comme lu
                      </button>
                    )}
                  </div>
                  {notificationsQuery.isError ? (
                    <div className="notification-empty" role="alert">
                      <p>Impossible de charger les notifications.</p>
                      <button className="btn-ghost" onClick={() => void notificationsQuery.refetch()}>Réessayer</button>
                    </div>
                  ) : notificationsQuery.isLoading ? (
                    <div className="notification-empty">Chargement des notifications…</div>
                  ) : displayedNotifications.length ? (
                    <div className="notification-list">
                      {displayedNotifications.map((notification) => {
                        const unread = !readNotificationIds.includes(notification.id);
                        return (
                          <button
                            key={notification.id}
                            className={`notification-item${unread ? " unread" : ""}`}
                            onClick={() => {
                              markNotificationsRead([notification.id]);
                              setNotificationsOpen(false);
                              navigate(notification.href);
                            }}
                          >
                            <span className="notification-item-title">{notification.title}</span>
                            <span className="notification-item-message">{notification.message}</span>
                            <time dateTime={notification.createdAt}>
                              {new Date(notification.createdAt).toLocaleString("fr-FR")}
                            </time>
                          </button>
                        );
                      })}
                    </div>
                  ) : (
                    <div className="notification-empty">Aucune notification pour le moment.</div>
                  )}
                </section>
              )}
            </div>
            <button className="icon-button" aria-label="Déconnexion" title="Déconnexion" onClick={onLogout}>
              <LogOut size={15} />
            </button>
          </div>
        </header>
        {mobileMenuOpen && <div className="mobile-nav">{nav}</div>}
        <main className="main-content">{children}</main>
      </div>
    </div>
  );
}

function Brand() {
  return (
    <Link to="/" className="brand" style={{ textDecoration: "none" }}>
      <div className="brand-mark"><ChartNoAxesCombined size={20} /></div>
      <div>
        <div className="brand-title">Souk Talents</div>
        <div className="brand-caption">Market intelligence</div>
      </div>
    </Link>
  );
}

function AuthPage({ onAuthenticated }: { onAuthenticated: (user: User) => void }) {
  const [mode, setMode] = useState<"login" | "register">("login");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [consent, setConsent] = useState(false);
  const [accountRole, setAccountRole] = useState<Role>("candidate");
  const [adminInviteCode, setAdminInviteCode] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const navigate = useNavigate();

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setError("");
    setBusy(true);
    try {
      if (mode === "register") {
        if (!consent) throw new Error("Le consentement explicite est requis pour créer un compte.");
        await apiRequest("/api/v1/auth/register", {
          method: "POST",
          body: JSON.stringify({
            email,
            password,
            consent,
            role: accountRole,
            ...(accountRole === "admin" ? { admin_invite_code: adminInviteCode } : {}),
          }),
        });
      }
      const currentUser = await login(email, password);
      onAuthenticated(currentUser);
      navigate("/");
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Connexion impossible.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="auth-page">
      <section className="auth-visual">
        <Brand />
        <div className="auth-visual-content">
          <p className="eyebrow" style={{ color: "#64d3c4" }}>L’emploi en mouvement</p>
          <h1>Le bon talent.<br /><span className="auth-accent">La bonne opportunité.</span></h1>
          <p>Comprendre les tendances, révéler les compétences et accélérer les rencontres professionnelles au Maroc.</p>
        </div>
        <div className="auth-foot">Kénitra · Casablanca · Rabat · Tout le Maroc</div>
      </section>
      <section className="auth-panel">
        <form className="auth-form" onSubmit={submit}>
          <p className="eyebrow">{mode === "login" ? "Bon retour" : "Créer un espace"}</p>
          <h2>{mode === "login" ? "Connectez-vous" : "Rejoignez Souk Talents"}</h2>
          <p>{mode === "login" ? "Accédez aux opportunités et aux tendances qui vous concernent." : "Choisissez votre espace. Votre consentement est requis."}</p>
          <div className="field">
            <label htmlFor="email">Adresse e-mail</label>
            <input id="email" className="input" type="email" autoComplete="email" value={email} onChange={(event) => setEmail(event.target.value)} required />
          </div>
          <div className="field">
            <label htmlFor="password">Mot de passe</label>
            <input id="password" className="input" type="password" autoComplete={mode === "login" ? "current-password" : "new-password"} value={password} onChange={(event) => setPassword(event.target.value)} minLength={mode === "register" ? 12 : 1} required />
          </div>
          {mode === "register" && (
            <>
              <div className="field">
                <label htmlFor="account-role">Type de compte</label>
                <select id="account-role" className="select" value={accountRole} onChange={(event) => setAccountRole(event.target.value as Role)}>
                  <option value="candidate">Candidat</option>
                  <option value="recruiter">Recruteur</option>
                  <option value="admin">Administrateur</option>
                </select>
              </div>
              {accountRole === "admin" && (
                <div className="field">
                  <label htmlFor="admin-invite">Code d’invitation administrateur</label>
                  <input id="admin-invite" className="input" type="password" autoComplete="off" value={adminInviteCode} onChange={(event) => setAdminInviteCode(event.target.value)} required />
                </div>
              )}
              <label className="consent-row">
                <input type="checkbox" checked={consent} onChange={(event) => setConsent(event.target.checked)} />
                <span>J’accepte le traitement des informations de mon profil pour le matching et je peux demander leur suppression à tout moment.</span>
              </label>
            </>
          )}
          {error && <div role="alert" className="error-banner">{error}</div>}
          <button className="btn" type="submit" disabled={busy} style={{ width: "100%", marginTop: 19, minHeight: 45 }}>
            {busy ? "Veuillez patienter…" : mode === "login" ? "Se connecter" : "Créer mon compte"} <ArrowRight size={15} />
          </button>
          <div className="auth-switch">
            {mode === "login" ? "Nouveau sur la plateforme ?" : "Vous avez déjà un compte ?"}
            <button type="button" onClick={() => { setError(""); setMode(mode === "login" ? "register" : "login"); }}>
              {mode === "login" ? "Créer un compte" : "Se connecter"}
            </button>
          </div>
          <p className="auth-switch" style={{ marginTop: 32 }}>
            <ShieldCheck size={13} style={{ display: "inline", verticalAlign: "middle", marginRight: 5 }} />
            Votre profil reste anonymisé ; le CV n’est transmis qu’aux recruteurs de vos candidatures.
          </p>
        </form>
      </section>
    </div>
  );
}

function PageHeading({
  eyebrow,
  title,
  description,
  action,
}: {
  eyebrow: string;
  title: string;
  description: string;
  action?: ReactNode;
}) {
  return (
    <div className="page-heading">
      <div>
        <p className="eyebrow">{eyebrow}</p>
        <h1 className="page-title">{title}</h1>
        <p className="page-description">{description}</p>
      </div>
      {action}
    </div>
  );
}

function LoadingPage({ label }: { label: string }) {
  return <div className="loading"><span className="spinner" />{label}</div>;
}

function QueryError({ error, retry }: { error: Error; retry?: () => void }) {
  return (
    <div className="error-banner" role="alert">
      {error.message}
      {retry && <button className="btn btn-secondary" style={{ marginLeft: 12, minHeight: 30 }} onClick={retry}>Réessayer</button>}
    </div>
  );
}

function EmptyState({ title, text, icon: Icon = CircleHelp }: { title: string; text: string; icon?: IconType }) {
  return (
    <div className="empty-state">
      <div className="empty-icon"><Icon size={19} /></div>
      <div style={{ color: "#34465c", fontWeight: 700, marginBottom: 6 }}>{title}</div>
      {text}
    </div>
  );
}

function StatCard({
  label,
  value,
  foot,
  icon: Icon,
  accent = false,
}: {
  label: string;
  value: string;
  foot: string;
  icon: IconType;
  accent?: boolean;
}) {
  return (
    <section className="card stat-card">
      <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
        <span className="stat-label">{label}</span>
        <span className="stat-icon" style={accent ? { background: "#fff2e4", color: "#c27a1b" } : undefined}><Icon size={17} /></span>
      </div>
      <div className="stat-value">{value}</div>
      <div className="stat-foot">{foot}</div>
    </section>
  );
}

function useOffers(params = "") {
  return useQuery({
    queryKey: ["offers", params],
    queryFn: () => apiRequest<Page<Offer>>(`/api/v1/offers?limit=100${params}`),
  });
}

function fileToBase64(file: File): Promise<string> {
  if (file.size > 5 * 1024 * 1024) {
    return Promise.reject(new Error("Le CV doit faire 5 Mo maximum."));
  }
  if (!/\.(pdf|docx)$/i.test(file.name)) {
    return Promise.reject(new Error("Choisissez un CV au format PDF ou DOCX."));
  }
  return new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onload = () => {
      const result = reader.result;
      if (typeof result !== "string") {
        reject(new Error("Lecture du CV impossible."));
        return;
      }
      const separator = result.indexOf(",");
      if (separator < 0) {
        reject(new Error("Format de fichier CV invalide."));
        return;
      }
      resolve(result.slice(separator + 1));
    };
    reader.onerror = () => reject(new Error("Lecture du CV impossible."));
    reader.readAsDataURL(file);
  });
}

function HomePage({ user }: { user: User }) {
  const isAdmin = user.role === "admin";
  const isRecruiter = RECRUITER_ROLES.includes(user.role);
  const dashboard = useQuery({
    queryKey: ["analytics-summary"],
    queryFn: () => apiRequest<DashboardSummary>("/api/v1/analytics/summary"),
    enabled: isAdmin,
  });
  const recruiterOffers = useQuery({
    queryKey: ["recruiter-offers"],
    queryFn: () => apiRequest<Page<Offer>>("/api/v1/recruiter/offers"),
    enabled: isRecruiter,
  });
  const recruiterApplications = useQuery({
    queryKey: ["recruiter-applications"],
    queryFn: () => apiRequest<Page<Application>>("/api/v1/recruiter/applications"),
    enabled: isRecruiter,
  });
  const offersQuery = useOffers();
  const profileQuery = useQuery({
    queryKey: ["candidate-profile"],
    queryFn: async () => {
      try {
        return await apiRequest<CandidateProfile>("/api/v1/candidates/me");
      } catch (error) {
        if ((error as ApiError).status === 404) return null;
        throw error;
      }
    },
    enabled: user.role === "candidate",
  });
  const candidateApplications = useQuery({
    queryKey: ["candidate-applications"],
    queryFn: () => apiRequest<Page<Application>>("/api/v1/candidates/me/applications"),
    enabled: user.role === "candidate",
  });
  const analytics = dashboard.data;
  const offers = offersQuery.data?.items ?? [];
  const totalOffers = analytics?.market.offers_count ?? offersQuery.data?.total ?? 0;
  const matchingCount = profileQuery.data
    ? offers.filter((offer) => offer.skills.some((skill) => profileQuery.data?.skills.includes(skill))).length
    : 0;
  const topSkills = analytics?.market.top_skills ?? countSkills(offers);
  const meanSalary = analytics?.market.salary_mad.mean ?? estimateMeanSalary(offers);
  const regionalData = Object.entries(analytics?.market.by_region ?? countFields(offers, "region"))
    .map(([name, value]) => ({ name: shortLabel(name), value }))
    .slice(0, 5);

  return (
    <>
      <PageHeading
        eyebrow={isAdmin ? "Administration · Maroc" : isRecruiter ? "Espace recruteur" : "Votre espace carrière"}
        title={user.role === "candidate" ? "Bonjour, explorons vos opportunités." : isRecruiter ? "Des talents aux bonnes compétences." : "Le marché, en un regard."}
        description={isAdmin ? "Suivez les indicateurs du marché et gérez les comptes de la plateforme." : isRecruiter ? "Publiez vos offres et consultez les candidats qui y ont postulé." : "Découvrez les offres qui correspondent à votre parcours et aux compétences recherchées."}
        action={<Link className="btn" to={isRecruiter ? "/recruiter" : isAdmin ? "/analytics" : "/offers"}>{isRecruiter ? "Mes offres & candidatures" : isAdmin ? "Voir les tendances" : "Explorer les offres"} <ArrowRight size={15} /></Link>}
      />
      {isAdmin && dashboard.isError && <QueryError error={dashboard.error} retry={() => void dashboard.refetch()} />}
      {offersQuery.isError && <QueryError error={offersQuery.error} retry={() => void offersQuery.refetch()} />}
      {user.role === "candidate" && profileQuery.isError && <QueryError error={profileQuery.error} retry={() => void profileQuery.refetch()} />}
      {user.role === "candidate" && candidateApplications.isError && <QueryError error={candidateApplications.error} retry={() => void candidateApplications.refetch()} />}
      {isRecruiter && recruiterOffers.isError && <QueryError error={recruiterOffers.error} retry={() => void recruiterOffers.refetch()} />}
      {isRecruiter && recruiterApplications.isError && <QueryError error={recruiterApplications.error} retry={() => void recruiterApplications.refetch()} />}
      <div className="stat-grid">
        <StatCard label="Offres actives" value={formatNumber(totalOffers)} foot="Dans le marché marocain" icon={BriefcaseBusiness} />
        <StatCard label={user.role === "candidate" ? "Correspondances" : isRecruiter ? "Mes offres" : "Régions couvertes"} value={user.role === "candidate" ? formatNumber(matchingCount) : isRecruiter ? formatNumber(recruiterOffers.data?.total ?? 0) : formatNumber(Object.keys(analytics?.market.by_region ?? countFields(offers, "region")).length)} foot={user.role === "candidate" ? "Partagent au moins une compétence" : isRecruiter ? "Offres publiées par vous" : "Avec des offres publiées"} icon={Sparkles} />
        {meanSalary != null && (
          <StatCard label="Salaire moyen" value={formatMoney(meanSalary)} foot="Valeurs publiées, en MAD" icon={Activity} />
        )}
        <StatCard label={user.role === "candidate" ? "Candidatures envoyées" : isRecruiter ? "Candidatures reçues" : "Compétences suivies"} value={user.role === "candidate" ? formatNumber(candidateApplications.data?.total ?? 0) : isRecruiter ? formatNumber(recruiterApplications.data?.total ?? 0) : formatNumber(topSkills.length)} foot={user.role === "candidate" ? "Avec votre CV" : isRecruiter ? "À vos offres" : "Dans le référentiel analysé"} icon={ClipboardList} accent />
      </div>
      {offersQuery.isLoading ? <LoadingPage label="Chargement des données…" /> : (
        <div className="dashboard-grid">
          <section className="card card-pad">
            <div className="card-title-row">
              <div><h2 className="card-title">Compétences les plus demandées</h2><div className="card-subtitle">Répartition issue des offres actuellement chargées</div></div>
              <span className="badge green">Top marché</span>
            </div>
            {topSkills.length ? <SkillBars items={topSkills.slice(0, 8)} /> : <EmptyState title="Pas encore de données" text="Les compétences apparaîtront lorsque des offres seront disponibles." />}
          </section>
          <section className="card card-pad">
            <div className="card-title-row">
              <div><h2 className="card-title">Offres par région</h2><div className="card-subtitle">Principaux bassins de recrutement</div></div>
              <MapPin size={16} color="#087f78" />
            </div>
            {regionalData.length ? <DistributionList items={regionalData} /> : <EmptyState title="Régions indisponibles" text="Aucune région n’est renseignée dans les offres." />}
          </section>
        </div>
      )}
      <section className="card card-pad section-spacer">
        <div className="card-title-row">
          <div><h2 className="card-title">{user.role === "candidate" ? "Offres récentes pour vous" : "Offres récemment observées"}</h2><div className="card-subtitle">Un aperçu des opportunités récentes</div></div>
          <Link to="/offers" className="btn btn-secondary">Toutes les offres <ArrowRight size={14} /></Link>
        </div>
        {offers.length ? <OfferTable offers={offers.slice(0, 5)} /> : offersQuery.isLoading ? <LoadingPage label="Chargement des offres…" /> : <EmptyState title="Aucune offre disponible" text="Relancez la collecte ou le pipeline ETL pour alimenter le catalogue." icon={BriefcaseBusiness} />}
      </section>
      {user.role === "candidate" && (
        <section className="card card-pad section-spacer">
          <div className="card-title-row">
            <div><h2 className="card-title">Mes candidatures</h2><div className="card-subtitle">Suivez les offres auxquelles vous avez postulé avec votre CV.</div></div>
            <Link to="/offers" className="btn btn-secondary">Postuler <ArrowRight size={14} /></Link>
          </div>
          {candidateApplications.data?.items.length
            ? <div className="table-wrap"><table><thead><tr><th>Offre</th><th>Entreprise</th><th>Date</th><th>Statut</th></tr></thead><tbody>
              {candidateApplications.data.items.slice(0, 5).map((application) => (
                <tr key={application.id}><td>{application.offer?.title ?? "Offre indisponible"}</td><td>{application.offer?.company ?? "—"}</td><td>{new Date(application.created_at).toLocaleDateString("fr-FR")}</td><td><span className="badge green">Transmise</span></td></tr>
              ))}
            </tbody></table></div>
            : <EmptyState title="Aucune candidature envoyée" text="Les offres publiées par les recruteurs permettent de joindre votre CV directement." icon={ClipboardList} />}
        </section>
      )}
      {isAdmin && dashboard.data?.forecast.limitation && (
        <p className="page-description" style={{ marginTop: 15 }}><CircleHelp size={13} style={{ display: "inline", verticalAlign: "middle" }} /> {dashboard.data.forecast.limitation}</p>
      )}
    </>
  );
}

function OffersPage({ user }: { user: User }) {
  const queryClient = useQueryClient();
  const automaticRefreshStarted = useRef(false);
  const [search, setSearch] = useState("");
  const [city, setCity] = useState("");
  const [sector, setSector] = useState("");
  const [page, setPage] = useState(0);
  const [match, setMatch] = useState<MatchResult | null>(null);
  const [matchError, setMatchError] = useState("");
  const pageSize = 50;
  const params = new URLSearchParams({ offset: String(page * pageSize), limit: String(pageSize) });
  if (search.trim()) params.set("q", search.trim());
  if (city) params.set("city", city);
  if (sector) params.set("sector", sector);
  const refreshStatusQuery = useQuery({
    queryKey: ["offers-refresh-status"],
    queryFn: () => apiRequest<OfferRefreshStatus>("/api/v1/offers/refresh"),
    refetchInterval: (query) => query.state.data?.status === "running" ? 3000 : false,
    refetchOnMount: "always",
  });
  const refreshMutation = useMutation({
    mutationFn: (force: boolean) => apiRequest<OfferRefreshStatus>(
      `/api/v1/offers/refresh${force ? "?force=true" : ""}`,
      { method: "POST" },
    ),
    onSuccess: (status) => {
      queryClient.setQueryData(["offers-refresh-status"], status);
    },
  });
  useEffect(() => {
    if (automaticRefreshStarted.current) return;
    automaticRefreshStarted.current = true;
    refreshMutation.mutate(false);
  }, [refreshMutation.mutate]);
  useEffect(() => {
    if (refreshStatusQuery.data?.status === "complete" || refreshStatusQuery.data?.status === "partial") {
      void queryClient.invalidateQueries({ queryKey: ["offers-list"] });
      void queryClient.invalidateQueries({ queryKey: ["offers"] });
      void queryClient.invalidateQueries({ queryKey: ["analytics"] });
    }
  }, [queryClient, refreshStatusQuery.data?.finished_at, refreshStatusQuery.data?.status]);
  const offersQuery = useQuery({
    queryKey: ["offers-list", search, city, sector, page],
    queryFn: () => apiRequest<Page<Offer>>(`/api/v1/offers?${params.toString()}`),
  });
  const applicationsQuery = useQuery({
    queryKey: ["candidate-applications"],
    queryFn: () => apiRequest<Page<Application>>("/api/v1/candidates/me/applications"),
    enabled: user.role === "candidate",
  });
  const matchMutation = useMutation({
    mutationFn: (offerId: string) => apiRequest<MatchResult>(`/api/v1/matching/offers/${encodeURIComponent(offerId)}/me`, { method: "POST" }),
    onSuccess: (result) => { setMatch(result); setMatchError(""); },
    onError: (error) => { setMatchError(error instanceof Error ? error.message : "Matching indisponible."); },
  });
  const applicationMutation = useMutation({
    mutationFn: async ({ offerId, file }: { offerId: string; file: File }) => {
      const cvBase64 = await fileToBase64(file);
      return apiRequest<Application>(`/api/v1/offers/${encodeURIComponent(offerId)}/apply`, {
        method: "POST",
        body: JSON.stringify({ cv_filename: file.name, cv_base64: cvBase64 }),
      });
    },
    onSuccess: async () => {
      await Promise.all([
        queryClient.invalidateQueries({ queryKey: ["candidate-applications"] }),
        queryClient.invalidateQueries({ queryKey: ["notifications", user.id] }),
      ]);
    },
  });
  const refreshStatus = refreshStatusQuery.data;
  const sourceDetails: Record<string, { name: string; url: string }> = {
    dreamjob: { name: "Dreamjob", url: "https://www.dreamjob.ma/emploi/" },
    emploi_public: { name: "Emploi Public (officiel)", url: "https://www.emploi-public.ma/fr/concours-liste" },
    emploisco: { name: "Emplois.co", url: "https://www.emplois.co/" },
  };
  const activeSourceEntries = Object.entries(refreshStatus?.sources ?? {})
    .filter(([source]) => sourceDetails[source] !== undefined);
  const activeSourcesUnavailable = activeSourceEntries.some(([, result]) => result.status !== "updated");
  const getSourceStatusMessage = (result: OfferRefreshStatus["sources"][string]) => {
    if (result.status === "updated") return `${result.offers} offres actualisées`;
    if (result.status === "stale") return `${result.retained} anciennes offres conservées`;
    return "Collecte indisponible";
  };
  const refreshMessage = refreshStatus?.status === "running"
    ? "Actualisation des sources en cours…"
    : refreshStatus?.status === "failed"
      ? "Actualisation échouée ; le catalogue existant est conservé."
      : activeSourcesUnavailable
      ? "Actualisation partielle : certaines sources n’ont pas répondu."
      : refreshStatus?.finished_at
        ? `Dernière actualisation : ${new Date(refreshStatus.finished_at).toLocaleString("fr-FR")}.`
        : "Vérification des sources…";
  const cities = [...new Set((offersQuery.data?.items ?? []).map((offer) => offer.city).filter(Boolean))].sort();
  const sectors = [...new Set((offersQuery.data?.items ?? []).map((offer) => offer.sector).filter(Boolean))].sort();
  return (
    <>
      <PageHeading
        eyebrow="Catalogue emploi"
        title="Trouvez votre prochain défi."
        description="Filtrez les opportunités actives et découvrez pourquoi un profil correspond à une offre."
        action={(
          <button
            type="button"
            className="btn btn-secondary"
            disabled={refreshStatus?.status === "running" || refreshMutation.isPending}
            onClick={() => refreshMutation.mutate(true)}
          >
            <RefreshCw size={14} className={refreshStatus?.status === "running" ? "spin" : ""} />
            {refreshStatus?.status === "running" ? "Actualisation…" : "Actualiser les offres"}
          </button>
        )}
      />
      <section className={`offer-refresh-status${refreshStatus?.status === "partial" || refreshStatus?.status === "failed" ? " warning" : ""}`} aria-live="polite">
        <span>{refreshMessage}</span>
        <div className="offer-source-status">
          {activeSourceEntries.map(([source, result]) => (
            <div className={`offer-source-item ${result.status}`} key={source}>
              <span className="offer-source-name">{sourceDetails[source]?.name ?? source}</span>
              <strong className="offer-source-count">
                {result.status === "updated"
                  ? `${result.offers} offres`
                  : result.status === "stale"
                    ? `${result.retained} anciennes`
                    : "Indisponible"}
              </strong>
              {result.status !== "updated" && (
                <span className="offer-source-message">{getSourceStatusMessage(result)}</span>
              )}
              {sourceDetails[source] && (
                <a href={sourceDetails[source].url} target="_blank" rel="noreferrer">
                  Consulter le site
                </a>
              )}
            </div>
          ))}
        </div>
      </section>
      {refreshMutation.isError && <QueryError error={refreshMutation.error} />}
      <div className="toolbar">
        <div style={{ position: "relative", flex: "1 1 240px" }}>
          <Search size={15} style={{ position: "absolute", left: 12, top: 13, color: "#8a98a8" }} />
          <input className="input" style={{ paddingLeft: 36 }} value={search} onChange={(event) => { setPage(0); setSearch(event.target.value); }} placeholder="Intitulé, entreprise, mot-clé…" aria-label="Rechercher une offre" />
        </div>
        <select className="select" aria-label="Filtrer par ville" value={city} onChange={(event) => { setPage(0); setCity(event.target.value); }}>
          <option value="">Toutes les villes</option>{cities.map((value) => <option key={value}>{value}</option>)}
        </select>
        <select className="select" aria-label="Filtrer par secteur" value={sector} onChange={(event) => { setPage(0); setSector(event.target.value); }}>
          <option value="">Tous les secteurs</option>{sectors.map((value) => <option key={value}>{value}</option>)}
        </select>
        <span className="badge">{offersQuery.data?.total ?? "—"} résultats</span>
      </div>
      {matchError && <div className="error-banner" role="alert">{matchError}</div>}
      {applicationMutation.isError && <QueryError error={applicationMutation.error} />}
      {applicationMutation.isSuccess && <div className="success-banner">Votre candidature et votre CV ont été transmis au recruteur.</div>}
      {match && <MatchExplanation result={match} onClose={() => setMatch(null)} />}
      {offersQuery.isError ? <QueryError error={offersQuery.error} retry={() => void offersQuery.refetch()} /> : offersQuery.isLoading ? <LoadingPage label="Recherche des offres…" /> : (
        <>
          {offersQuery.data?.items.length ? (
            <div className="offer-grid">
              {offersQuery.data.items.map((offer) => (
                <OfferCard
                  key={offer.id}
                  offer={offer}
                  canMatch={user.role === "candidate"}
                  onMatch={() => matchMutation.mutate(offer.id)}
                  matching={matchMutation.isPending}
                  canApply={user.role === "candidate" && Boolean(offer.can_apply)}
                  hasApplied={(applicationsQuery.data?.items ?? []).some((application) => application.offer_id === offer.id)}
                  onApply={(file) => applicationMutation.mutate({ offerId: offer.id, file })}
                  applying={applicationMutation.isPending && applicationMutation.variables?.offerId === offer.id}
                />
              ))}
            </div>
          ) : <section className="card"><EmptyState title="Aucun résultat" text="Modifiez vos filtres ou vérifiez que le pipeline de collecte a fourni des offres." icon={FileSearch} /></section>}
          <div className="pagination">
            <span>{offersQuery.data?.total ?? 0} offre(s)</span>
            <div style={{ display: "flex", gap: 7 }}>
              <button className="icon-button" aria-label="Page précédente" disabled={page === 0} onClick={() => setPage((value) => Math.max(0, value - 1))}><ChevronLeft size={15} /></button>
              <span style={{ alignSelf: "center" }}>Page {page + 1}</span>
              <button className="icon-button" aria-label="Page suivante" disabled={(page + 1) * pageSize >= (offersQuery.data?.total ?? 0)} onClick={() => setPage((value) => value + 1)}><ChevronRight size={15} /></button>
            </div>
          </div>
        </>
      )}
    </>
  );
}

function OfferCard({
  offer,
  canMatch,
  onMatch,
  matching,
  canApply,
  hasApplied,
  onApply,
  applying,
}: {
  offer: Offer;
  canMatch: boolean;
  onMatch: () => void;
  matching: boolean;
  canApply: boolean;
  hasApplied: boolean;
  onApply: (file: File) => void;
  applying: boolean;
}) {
  const cvInput = useRef<HTMLInputElement>(null);
  const [descriptionExpanded, setDescriptionExpanded] = useState(false);
  const description = offer.description || "Aucune description disponible pour cette offre.";
  const hasLongDescription = description.length > 280;
  return (
    <article className="card offer-card">
      <div className="offer-top">
        <div>
          <h2 className="offer-title">{offer.title}</h2>
          <div className="offer-company"><Building2 size={12} style={{ display: "inline", verticalAlign: "middle", marginRight: 4 }} />{offer.company}</div>
          <div className={`badge${offer.source === "platform" || offer.data_quality === "real" ? " green" : offer.data_quality === "fallback" ? " amber" : ""}`} style={{ marginTop: 7 }}>
            {offer.source === "platform" ? "Offre publiée sur la plateforme" : offer.data_quality === "real" ? "Annonce collectée" : offer.data_quality === "fallback" ? "Donnée de démonstration" : "Origine à vérifier"}
          </div>
        </div>
        <span className="badge green">{offer.contract_type || "CDI"}</span>
      </div>
      <div className="offer-meta">
        <span><MapPin size={12} style={{ display: "inline", verticalAlign: "middle", marginRight: 4 }} />{offer.city || "Maroc"}</span>
        <span>{offer.sector || "Secteur non précisé"}</span>
        <span>{offer.experience_years == null ? "Expérience flexible" : `${offer.experience_years}+ ans`}</span>
        {offer.application_deadline && <span>Date limite : {offer.application_deadline}</span>}
      </div>
      <p className={`offer-description${descriptionExpanded ? " expanded" : ""}`}>{description}</p>
      {hasLongDescription && (
        <button
          type="button"
          className="offer-description-toggle"
          aria-expanded={descriptionExpanded}
          onClick={() => setDescriptionExpanded((expanded) => !expanded)}
        >
          {descriptionExpanded ? "Réduire" : "Lire la suite"}
        </button>
      )}
      <div className="tag-list">
        {(offer.skills ?? []).slice(0, 5).map((skill) => <span className="badge" key={skill}>{skill}</span>)}
      </div>
      <div className="offer-bottom">
        <div className="salary">
          {offer.salary_min_mad == null && offer.salary_max_mad == null
            ? "Salaire non communiqué"
            : `${formatMoney(offer.salary_min_mad)} – ${formatMoney(offer.salary_max_mad)}`}
        </div>
        <div style={{ display: "flex", gap: 8, flexWrap: "wrap" }}>
          {canMatch && <button className="btn btn-secondary" disabled={matching} onClick={onMatch}><Sparkles size={14} /> Voir mon match</button>}
          {canApply && (
            <>
              <input
                ref={cvInput}
                type="file"
                accept=".pdf,.docx,application/pdf,application/vnd.openxmlformats-officedocument.wordprocessingml.document"
                hidden
                onChange={(event) => {
                  const file = event.target.files?.[0];
                  if (file) onApply(file);
                  event.target.value = "";
                }}
              />
              <button
                className="btn"
                disabled={applying || hasApplied}
                onClick={() => cvInput.current?.click()}
                title="CV PDF ou DOCX, 5 Mo maximum"
              >
                {hasApplied ? "Candidature envoyée" : applying ? "Envoi…" : "Postuler avec mon CV"}
              </button>
            </>
          )}
          {offer.application_mode === "external" && offer.url && !offer.url.includes("example.com") && (
            <a className="btn btn-secondary" href={offer.url} target="_blank" rel="noreferrer">Voir l’annonce source <ArrowUpRight size={14} /></a>
          )}
        </div>
      </div>
    </article>
  );
}

function MatchExplanation({ result, onClose }: { result: MatchResult; onClose: () => void }) {
  const criteria = Object.entries(result.criteria);
  return (
    <section className="card card-pad" style={{ marginBottom: 18, borderColor: "#a9ded5" }}>
      <div className="card-title-row">
        <div>
          <p className="eyebrow">Match expliqué</p>
          <h2 className="card-title">Votre score : {result.score}/100</h2>
          <div className="card-subtitle">
            Similarité : {result.similarity_method} · Données prises en compte : {result.coverage}%
          </div>
        </div>
        <button className="icon-button" aria-label="Fermer les résultats" onClick={onClose}><X size={15} /></button>
      </div>
      <div className="match-criteria">
        {criteria.length ? criteria.map(([name, criterion]) => (
          <span className="badge" key={name}>{criterionLabel(name)} · {criterion.score}% · poids {criterion.weight}%</span>
        )) : <span className="card-subtitle">Informations insuffisantes pour évaluer cette offre et ce profil.</span>}
      </div>
      <div className="dashboard-grid" style={{ marginTop: 17 }}>
        <SkillSummary title="Compétences en commun" skills={result.skills_in_common} empty="Aucune compétence commune détectée." green />
        <SkillSummary title="À renforcer" skills={[...result.missing_required_skills, ...result.missing_optional_skills]} empty="Votre profil couvre les compétences listées." />
      </div>
    </section>
  );
}

function SkillSummary({ title, skills, empty, green = false }: { title: string; skills: string[]; empty: string; green?: boolean }) {
  return (
    <div>
      <div className="match-label">{title}</div>
      <div className="tag-list">{skills.length ? skills.map((skill) => <span key={skill} className={`badge${green ? " green" : " amber"}`}>{skill}</span>) : <span className="card-subtitle">{empty}</span>}</div>
    </div>
  );
}

function ProfilePage({ user }: { user: User }) {
  const queryClient = useQueryClient();
  const profileQuery = useQuery({
    queryKey: ["candidate-profile"],
    queryFn: async () => {
      try {
        return await apiRequest<CandidateProfile>("/api/v1/candidates/me");
      } catch (error) {
        if ((error as ApiError).status === 404) return null;
        throw error;
      }
    },
  });
  const [form, setForm] = useState({
    city: "",
    region: "",
    role: "",
    experience_years: 0,
    education_level: "Bac+5",
    languagesText: "Français",
    skillsText: "",
    summary: "",
  });
  const [profileLoaded, setProfileLoaded] = useState(false);
  const [cvFile, setCvFile] = useState<File | null>(null);
  const cvInputRef = useRef<HTMLInputElement>(null);
  useEffect(() => {
    if (profileQuery.isSuccess && !profileLoaded) {
      if (profileQuery.data) {
        const profile = profileQuery.data;
        setForm({
          city: profile.city,
          region: profile.region,
          role: profile.role,
          experience_years: profile.experience_years,
          education_level: profile.education_level,
          languagesText: (profile.languages ?? []).join(", "),
          skillsText: (profile.skills ?? []).join(", "),
          summary: profile.summary ?? "",
        });
      }
      setProfileLoaded(true);
    }
  }, [profileLoaded, profileQuery.data, profileQuery.isSuccess]);
  const saveMutation = useMutation({
    mutationFn: (payload: Omit<CandidateProfile, "id" | "status">) => apiRequest<CandidateProfile>("/api/v1/candidates/me", { method: "PUT", body: JSON.stringify(payload) }),
    onSuccess: async () => {
      await queryClient.invalidateQueries({ queryKey: ["candidate-profile"] });
    },
  });
  const extractCvMutation = useMutation({
    mutationFn: async (file: File) => {
      return apiRequest<ExtractedCandidateProfile>("/api/v1/candidates/me/extract-cv", {
        method: "POST",
        body: JSON.stringify({ cv_filename: file.name, cv_base64: await fileToBase64(file) }),
      });
    },
    onSuccess: (profile) => {
      setForm((current) => ({
        ...current,
        city: profile.city ?? current.city,
        region: profile.region ?? current.region,
        role: profile.role ?? current.role,
        experience_years: profile.experience_years ?? current.experience_years,
        education_level: profile.education_level ?? current.education_level,
        languagesText: profile.languages?.join(", ") ?? current.languagesText,
        skillsText: profile.skills?.join(", ") ?? current.skillsText,
        summary: profile.summary ?? current.summary,
      }));
      setCvFile(null);
      if (cvInputRef.current) cvInputRef.current.value = "";
    },
  });
  const deleteMutation = useMutation({
    mutationFn: () => apiRequest<void>("/api/v1/auth/me", { method: "DELETE" }),
    onSuccess: () => { logout(); window.location.reload(); },
  });

  function parseList(value: string) {
    return value.split(",").map((item) => item.trim()).filter(Boolean);
  }

  const cityOptions = CITY_OPTIONS.filter(
    (city) => !form.region || CITY_REGION_MAP[city] === form.region,
  );

  return (
    <>
      <PageHeading eyebrow="Votre espace candidat" title="Un profil clair, des matchs pertinents." description={`Connecté en tant que ${user.email}. Complétez vos informations pour recevoir des correspondances plus précises.`} />
      {profileQuery.isError && <QueryError error={profileQuery.error} retry={() => void profileQuery.refetch()} />}
      {saveMutation.isError && <QueryError error={saveMutation.error} />}
      {saveMutation.isSuccess && <div className="success-banner">Votre profil a été enregistré.</div>}
      {extractCvMutation.isError && <QueryError error={extractCvMutation.error} />}
      {extractCvMutation.isSuccess && <div className="success-banner">Profil prérempli depuis le CV. Vérifiez les informations avant de les enregistrer.</div>}
      {deleteMutation.isError && <QueryError error={deleteMutation.error} />}
      <div className="dashboard-grid" style={{ alignItems: "start" }}>
        <section className="card card-pad">
          <div className="card-title-row"><div><h2 className="card-title">Informations professionnelles</h2><div className="card-subtitle">Ces données servent au matching, pas à l’affichage public.</div></div><ShieldCheck size={17} color="#087f78" /></div>
          <div className="field section-spacer">
            <label htmlFor="profile-cv">Préremplir à partir de votre CV (facultatif)</label>
            <div className="card-subtitle">Sélectionnez un PDF ou DOCX pour préremplir automatiquement les champs, sans enregistrer le fichier. Vérifiez et modifiez les informations ; vous pouvez aussi remplir le formulaire manuellement.</div>
            <div className="form-grid" style={{ gridTemplateColumns: "minmax(0, 1fr) auto", alignItems: "end", marginTop: 10 }}>
              <input ref={cvInputRef} id="profile-cv" className="input" type="file" disabled={extractCvMutation.isPending} accept=".pdf,.docx,application/pdf,application/vnd.openxmlformats-officedocument.wordprocessingml.document" onChange={(event) => {
                const file = event.target.files?.[0] ?? null;
                setCvFile(file);
                extractCvMutation.reset();
                if (file) extractCvMutation.mutate(file);
              }} />
              {cvFile && extractCvMutation.isError && (
                <button className="btn btn-secondary" type="button" onClick={() => extractCvMutation.mutate(cvFile)}>Réessayer</button>
              )}
            </div>
            {extractCvMutation.isPending && <div className="card-subtitle" role="status">Analyse du CV en cours…</div>}
          </div>
          <form onSubmit={(event) => {
            event.preventDefault();
            saveMutation.mutate({
              city: form.city,
              region: form.region,
              role: form.role,
              experience_years: form.experience_years,
              education_level: form.education_level,
              languages: parseList(form.languagesText),
              skills: parseList(form.skillsText),
              summary: form.summary,
            });
          }}>
            <div className="form-grid">
              <Field label="Métier visé">
                <input className="input" value={form.role} onChange={(event) => setForm({ ...form, role: event.target.value })} placeholder="Data Engineer" required />
              </Field>
              <Field label="Ville">
                <select
                  className="select"
                  value={form.city}
                  onChange={(event) => {
                    const city = event.target.value;
                    setForm((current) => ({
                      ...current,
                      city,
                      region: CITY_REGION_MAP[city] ?? "",
                    }));
                  }}
                  required
                  aria-label="Ville"
                >
                  <option value="">Choisir une ville</option>
                  {cityOptions.map((city) => <option key={city} value={city}>{city}</option>)}
                </select>
              </Field>
              <Field label="Région">
                <select
                  className="select"
                  value={form.region}
                  onChange={(event) => {
                    const region = event.target.value;
                    setForm((current) => ({
                      ...current,
                      region,
                      city: CITY_REGION_MAP[current.city] === region ? current.city : "",
                    }));
                  }}
                  required
                  aria-label="Région"
                >
                  <option value="">Choisir une région</option>
                  {REGION_OPTIONS.map((region) => <option key={region} value={region}>{region}</option>)}
                </select>
              </Field>
              <Field label="Années d’expérience">
                <input className="input" type="number" min={0} max={60} value={form.experience_years} onChange={(event) => setForm({ ...form, experience_years: Number(event.target.value) })} />
              </Field>
              <Field label="Niveau d’études">
                <select className="select" value={form.education_level} onChange={(event) => setForm({ ...form, education_level: event.target.value })}>
                  {["Bac+2", "Bac+3", "Bac+5", "Ingénieur", "Master", "Doctorat"].map((item) => <option key={item}>{item}</option>)}
                </select>
              </Field>
              <Field label="Langues (séparées par des virgules)">
                <input className="input" value={form.languagesText} onChange={(event) => setForm({ ...form, languagesText: event.target.value })} />
              </Field>
              <Field label="Compétences (séparées par des virgules)" full>
                <input className="input" value={form.skillsText} onChange={(event) => setForm({ ...form, skillsText: event.target.value })} placeholder="Python, SQL, Spark" required />
              </Field>
              <Field label="Résumé professionnel" full>
                <textarea className="textarea" value={form.summary ?? ""} onChange={(event) => setForm({ ...form, summary: event.target.value })} placeholder="Présentez brièvement vos projets et objectifs…" />
              </Field>
            </div>
            <button className="btn" type="submit" disabled={saveMutation.isPending} style={{ marginTop: 18 }}><Check size={14} />{saveMutation.isPending ? "Enregistrement…" : "Enregistrer mon profil"}</button>
          </form>
        </section>
        <aside className="card card-pad">
          <div className="card-title-row"><h2 className="card-title">Confidentialité et données</h2><ShieldCheck size={17} color="#087f78" /></div>
          <p className="offer-description">Votre identité et vos coordonnées ne sont pas communiquées dans la recherche de talents. Seules les informations professionnelles nécessaires au matching sont partagées.</p>
          <div className="section-spacer"><span className="badge green">Consentement actif</span></div>
          <div style={{ borderTop: "1px solid #edf1f5", marginTop: 20, paddingTop: 17 }}>
            <div className="card-title" style={{ color: "#9b4844" }}>Droit à l’effacement</div>
            <p className="card-subtitle" style={{ lineHeight: 1.7 }}>Vous pouvez supprimer votre compte et votre profil. Cette action est définitive.</p>
            <button className="btn btn-secondary" style={{ color: "#a84d47" }} disabled={deleteMutation.isPending} onClick={() => { if (window.confirm("Supprimer définitivement votre compte et vos données de profil ?")) deleteMutation.mutate(); }}>Supprimer mon compte</button>
          </div>
        </aside>
      </div>
    </>
  );
}

function Field({ label, children, full = false }: { label: string; children: ReactNode; full?: boolean }) {
  return <div className={`field${full ? " full" : ""}`}><label>{label}</label>{children}</div>;
}

function RecruiterPage() {
  const queryClient = useQueryClient();
  const [draft, setDraft] = useState({
    title: "",
    company: "",
    city: "",
    region: "",
    sector: "",
    contract_type: "CDI",
    salary_min_mad: "",
    salary_max_mad: "",
    experience_years: "",
    education_level: "",
    skills: "",
    description: "",
  });
  const offersQuery = useQuery({
    queryKey: ["recruiter-offers"],
    queryFn: () => apiRequest<Page<Offer>>("/api/v1/recruiter/offers"),
  });
  const applicationsQuery = useQuery({
    queryKey: ["recruiter-applications"],
    queryFn: () => apiRequest<Page<Application>>("/api/v1/recruiter/applications"),
  });
  const createOffer = useMutation({
    mutationFn: () => {
      const skills = draft.skills.split(",").map((item) => item.trim()).filter(Boolean);
      return apiRequest<Offer>("/api/v1/recruiter/offers", {
        method: "POST",
        body: JSON.stringify({
          title: draft.title,
          company: draft.company,
          city: draft.city,
          region: draft.region,
          sector: draft.sector || "Autre",
          contract_type: draft.contract_type,
          salary_min_mad: draft.salary_min_mad ? Number(draft.salary_min_mad) : null,
          salary_max_mad: draft.salary_max_mad ? Number(draft.salary_max_mad) : null,
          experience_years: draft.experience_years ? Number(draft.experience_years) : null,
          education_level: draft.education_level || "Non précisé",
          languages: [],
          skills,
          required_skills: skills,
          optional_skills: [],
          description: draft.description,
        }),
      });
    },
    onSuccess: async () => {
      setDraft((current) => ({ ...current, title: "", description: "", skills: "" }));
      await Promise.all([
        queryClient.invalidateQueries({ queryKey: ["recruiter-offers"] }),
        queryClient.invalidateQueries({ queryKey: ["offers"] }),
        queryClient.invalidateQueries({ queryKey: ["offers-list"] }),
      ]);
    },
  });
  const cvDownload = useMutation({
    mutationFn: (application: Application) => downloadCv(application.id, application.cv_filename),
  });

  return (
    <>
      <PageHeading
        eyebrow="Espace recruteur"
        title="Vos offres et vos candidatures."
        description="Publiez vos offres : les candidats pourront y joindre leur CV, visible uniquement par votre compte."
      />
      {offersQuery.isError && <QueryError error={offersQuery.error} retry={() => void offersQuery.refetch()} />}
      {applicationsQuery.isError && <QueryError error={applicationsQuery.error} retry={() => void applicationsQuery.refetch()} />}
      {createOffer.isError && <QueryError error={createOffer.error} />}
      {createOffer.isSuccess && <div className="success-banner">Votre offre est publiée et visible dans le catalogue.</div>}
      {cvDownload.isError && <QueryError error={cvDownload.error} />}
      <div className="dashboard-grid" style={{ alignItems: "start" }}>
        <section className="card card-pad">
          <div className="card-title-row">
            <div><h2 className="card-title">Publier une offre</h2><div className="card-subtitle">Les candidatures seront réservées à votre compte.</div></div>
            <Plus size={17} color="#087f78" />
          </div>
          <form onSubmit={(event) => { event.preventDefault(); createOffer.mutate(); }}>
            <div className="form-grid">
              <Field label="Intitulé du poste">
                <input className="input" value={draft.title} onChange={(event) => setDraft({ ...draft, title: event.target.value })} required maxLength={200} />
              </Field>
              <Field label="Entreprise">
                <input className="input" value={draft.company} onChange={(event) => setDraft({ ...draft, company: event.target.value })} required maxLength={200} />
              </Field>
              <Field label="Ville">
                <input className="input" value={draft.city} onChange={(event) => setDraft({ ...draft, city: event.target.value })} required />
              </Field>
              <Field label="Région">
                <input className="input" value={draft.region} onChange={(event) => setDraft({ ...draft, region: event.target.value })} required />
              </Field>
              <Field label="Secteur">
                <input className="input" value={draft.sector} onChange={(event) => setDraft({ ...draft, sector: event.target.value })} placeholder="Technologies" />
              </Field>
              <Field label="Type de contrat">
                <select className="select" value={draft.contract_type} onChange={(event) => setDraft({ ...draft, contract_type: event.target.value })}>
                  {["CDI", "CDD", "Freelance", "Stage", "Alternance"].map((item) => <option key={item}>{item}</option>)}
                </select>
              </Field>
              <Field label="Salaire minimum (MAD)">
                <input className="input" type="number" min={0} value={draft.salary_min_mad} onChange={(event) => setDraft({ ...draft, salary_min_mad: event.target.value })} />
              </Field>
              <Field label="Salaire maximum (MAD)">
                <input className="input" type="number" min={0} value={draft.salary_max_mad} onChange={(event) => setDraft({ ...draft, salary_max_mad: event.target.value })} />
              </Field>
              <Field label="Expérience requise (années)">
                <input className="input" type="number" min={0} max={60} value={draft.experience_years} onChange={(event) => setDraft({ ...draft, experience_years: event.target.value })} />
              </Field>
              <Field label="Niveau d’études">
                <input className="input" value={draft.education_level} onChange={(event) => setDraft({ ...draft, education_level: event.target.value })} placeholder="Bac+5" />
              </Field>
              <Field label="Compétences (séparées par des virgules)" full>
                <input className="input" value={draft.skills} onChange={(event) => setDraft({ ...draft, skills: event.target.value })} placeholder="Python, SQL, Docker" />
              </Field>
              <Field label="Description du poste" full>
                <textarea className="textarea" value={draft.description} onChange={(event) => setDraft({ ...draft, description: event.target.value })} required minLength={20} maxLength={10_000} />
              </Field>
            </div>
            <button className="btn" type="submit" disabled={createOffer.isPending} style={{ marginTop: 16 }}>
              <Plus size={14} />{createOffer.isPending ? "Publication…" : "Publier l’offre"}
            </button>
          </form>
          <div className="section-spacer">
            <div className="card-title-row"><h2 className="card-title">Mes offres publiées</h2><span className="badge">{offersQuery.data?.total ?? 0}</span></div>
            {offersQuery.data?.items.length
              ? <OfferTable offers={offersQuery.data.items} />
              : <EmptyState title="Aucune offre publiée" text="Ajoutez une offre pour recevoir des candidatures avec CV." icon={BriefcaseBusiness} />}
          </div>
        </section>
        <section className="card card-pad">
          <div className="card-title-row">
            <div><h2 className="card-title">Candidatures reçues</h2><div className="card-subtitle">Candidats et CV pour vos propres offres uniquement.</div></div>
            <span className="badge green">{applicationsQuery.data?.total ?? 0}</span>
          </div>
          {applicationsQuery.data?.items.length ? (
            <div style={{ display: "grid", gap: 12 }}>
              {applicationsQuery.data.items.map((application) => (
                <article className="card card-pad" key={application.id}>
                  <div className="card-title-row">
                    <div>
                      <div className="table-primary">{application.candidate?.role || "Candidat"}</div>
                      <div className="table-secondary">{application.candidate_email}</div>
                    </div>
                    <button className="btn btn-secondary" disabled={cvDownload.isPending} onClick={() => cvDownload.mutate(application)}>
                      <FileSearch size={14} /> Télécharger le CV
                    </button>
                  </div>
                  <div className="offer-meta">
                    <span>{application.offer?.title ?? "Offre supprimée"}</span>
                    <span>{application.candidate?.city || "Ville non renseignée"}</span>
                    <span>{application.candidate?.experience_years ?? 0} ans d’expérience</span>
                  </div>
                  <div className="tag-list">
                    {(application.candidate?.skills ?? []).slice(0, 6).map((skill) => <span className="badge" key={skill}>{skill}</span>)}
                    <span className="badge green">{new Date(application.created_at).toLocaleDateString("fr-FR")}</span>
                  </div>
                </article>
              ))}
            </div>
          ) : <EmptyState title="Pas encore de candidature" text="Les candidatures à vos offres apparaîtront ici avec leur CV." icon={Users} />}
        </section>
      </div>
    </>
  );
}

function TalentsPage() {
  const [city, setCity] = useState("");
  const [role, setRole] = useState("");
  const [skill, setSkill] = useState("");
  const [offerId, setOfferId] = useState("");
  const offersQuery = useQuery({
    queryKey: ["recruiter-offers"],
    queryFn: () => apiRequest<Page<Offer>>("/api/v1/recruiter/offers"),
  });
  useEffect(() => {
    if (!offerId && offersQuery.data?.items.length) {
      setOfferId(offersQuery.data.items[0].id);
    }
  }, [offerId, offersQuery.data]);
  const [search, setSearch] = useState(false);
  const params = new URLSearchParams({ limit: "50" });
  if (city.trim()) params.set("city", city.trim());
  if (role.trim()) params.set("role", role.trim());
  if (skill.trim()) params.set("skill", skill.trim());
  const talentQuery = useQuery({
    queryKey: ["talents", city, role, skill],
    queryFn: () => apiRequest<Page<CandidateResult>>(`/api/v1/candidates/search?${params.toString()}`),
    enabled: search,
  });
  const rankMutation = useMutation({
    mutationFn: (id: string) => apiRequest<{ offer_id: string; items: MatchResult[]; total_candidates: number }>(`/api/v1/matching/offers/${encodeURIComponent(id)}/rank?limit=10`, { method: "POST" }),
  });
  return (
    <>
      <PageHeading eyebrow="Recherche recruteur" title="Faites émerger les bons profils." description="Recherchez les candidats qui ont postulé à vos offres. Les coordonnées restent privées ; les CV sont disponibles dans vos candidatures." />
      <section className="card card-pad">
        <div className="toolbar">
          <input className="input" value={city} onChange={(event) => setCity(event.target.value)} placeholder="Ville (ex. Rabat)" aria-label="Ville candidat" />
          <input className="input" value={role} onChange={(event) => setRole(event.target.value)} placeholder="Métier visé" aria-label="Métier candidat" />
          <input className="input" value={skill} onChange={(event) => setSkill(event.target.value)} placeholder="Compétence" aria-label="Compétence candidate" />
          <button className="btn" onClick={() => setSearch(true)}><Search size={14} /> Rechercher</button>
        </div>
        <div className="toolbar" style={{ borderTop: "1px solid #edf1f5", paddingTop: 14 }}>
          <select className="select" style={{ flex: "1 1 240px" }} value={offerId} onChange={(event) => { setOfferId(event.target.value); rankMutation.reset(); }} aria-label="Offre pour classer les candidats">
            <option value="">Choisir une offre pour classer les profils</option>
            {(offersQuery.data?.items ?? []).map((offer) => <option value={offer.id} key={offer.id}>{offer.title} · {offer.company}</option>)}
          </select>
          <button className="btn btn-secondary" disabled={!offerId || rankMutation.isPending} onClick={() => rankMutation.mutate(offerId)}><Sparkles size={14} />{rankMutation.isPending ? "Classement…" : "Classer les talents pour l’offre"}</button>
        </div>
        {offersQuery.isError && <QueryError error={offersQuery.error} />}
        {!offersQuery.isLoading && !offersQuery.isError && !offersQuery.data?.items.length && (
          <p className="card-subtitle">Publiez une offre pour pouvoir classer les candidatures.</p>
        )}
        {rankMutation.isError && <QueryError error={rankMutation.error} />}
        {rankMutation.data && rankMutation.data.offer_id === offerId && (
          <div className="section-spacer">
            <RankedMatches matches={rankMutation.data.items} totalCandidates={rankMutation.data.total_candidates} />
          </div>
        )}
        {talentQuery.isError && <QueryError error={talentQuery.error} retry={() => void talentQuery.refetch()} />}
        {talentQuery.data && (
          <div className="section-spacer">
            <div className="card-title-row"><h2 className="card-title">Profils correspondants</h2><span className="badge">{talentQuery.data.total} résultat(s)</span></div>
            {talentQuery.data.items.length ? <CandidateTable candidates={talentQuery.data.items} /> : <EmptyState title="Aucun profil trouvé" text="Essayez une autre ville ou une autre compétence." icon={Users} />}
          </div>
        )}
        {!search && !rankMutation.data && <EmptyState title="Commencez une recherche" text="Les résultats affichent uniquement les données professionnelles utiles au recrutement." icon={FileSearch} />}
      </section>
    </>
  );
}

function CandidateTable({ candidates }: { candidates: CandidateResult[] }) {
  return (
    <div className="table-wrap">
      <table>
        <thead><tr><th>Métier</th><th>Localisation</th><th>Expérience</th><th>Compétences</th><th>Études</th></tr></thead>
        <tbody>{candidates.map((candidate) => (
          <tr key={candidate.id}>
            <td><div className="table-primary">{candidate.role}</div><div className="table-secondary">Profil anonymisé · {candidate.id.slice(-4)}</div></td>
            <td>{candidate.city}<div className="table-secondary">{candidate.region}</div></td>
            <td>{candidate.experience_years ?? 0} ans</td>
            <td><div className="tag-list" style={{ margin: 0 }}>{(candidate.skills ?? []).slice(0, 4).map((value) => <span className="badge" key={value}>{value}</span>)}</div></td>
            <td>{candidate.education_level || "—"}</td>
          </tr>
        ))}</tbody>
      </table>
    </div>
  );
}

function RankedMatches({ matches, totalCandidates }: { matches: MatchResult[]; totalCandidates: number }) {
  return (
    <div className="card card-pad">
      <div className="card-title-row"><div><h3 className="card-title">Top correspondances</h3><div className="card-subtitle">{totalCandidates} candidature(s) classée(s) · Score pondéré et compétences manquantes</div></div><Sparkles size={16} color="#087f78" /></div>
      {matches.map((match, index) => (
        <div className="match-row" key={match.candidate_id}>
          <div><div className="table-primary">Profil #{index + 1}</div><div className="table-secondary">{match.candidate_id}</div></div>
          <div><div className="match-label">Compétences en commun</div><div className="match-criteria">{match.skills_in_common.map((skill) => <span className="badge green" key={skill}>{skill}</span>)}</div></div>
          <div className="score-pill">{Math.round(match.score)}</div>
          <div><div className="match-label">À renforcer</div><div className="match-criteria">{[...match.missing_required_skills, ...match.missing_optional_skills].slice(0, 4).map((skill) => <span className="badge amber" key={skill}>{skill}</span>)}</div></div>
        </div>
      ))}
      {!matches.length && <EmptyState title="Aucune candidature pour cette offre" text="Les profils apparaîtront ici dès qu’un candidat aura postulé à cette offre." />}
    </div>
  );
}

function AnalyticsPage() {
  const query = useQuery({
    queryKey: ["analytics-summary"],
    queryFn: () => apiRequest<DashboardSummary>("/api/v1/analytics/summary"),
  });
  if (query.isLoading) return <LoadingPage label="Analyse des tendances…" />;
  if (query.isError) return <QueryError error={query.error} retry={() => void query.refetch()} />;
  const data = query.data;
  if (!data) return <EmptyState title="Données analytiques indisponibles" text="Aucun rapport d’analyse n’a encore été généré." />;
  const regions = Object.entries(data.market.by_region).map(([name, value]) => ({ name: shortLabel(name), value }));
  const sectors = Object.entries(data.market.by_sector).map(([name, value]) => ({ name: shortLabel(name), value }));
  const topSkills = data.market.top_skills.slice(0, 10);
  const sectorColors = ["#087f78", "#83c9bf", "#7d9de2", "#e7b463", "#c5a5dd", "#81b7d4"];
  const forecastMonths = [...new Set(
    (data.forecast.forecast ?? []).flatMap((item) => Object.keys(item.forecast)),
  )].sort();
  const forecastSeries = forecastMonths.map((month) => {
    const row: Record<string, string | number> = { month };
    for (const item of data.forecast.forecast ?? []) {
      row[item.skill] = item.forecast[month] ?? 0;
    }
    return row;
  });
  const forecastSkills = (data.forecast.forecast ?? []).slice(0, 4).map((item) => item.skill);
  return (
    <>
      <PageHeading eyebrow="Tableau de bord administrateur" title="Le marché marocain, en mouvement." description="Indicateurs descriptifs et signaux de croissance du marché." action={<span className="badge green"><Activity size={12} style={{ marginRight: 5 }} />Données du rapport</span>} />
      <div className="stat-grid">
        <StatCard label="Offres analysées" value={formatNumber(data.market.offers_count)} foot="Dataset nettoyé" icon={BriefcaseBusiness} />
        {data.market.salary_mad.median != null && (
          <StatCard label="Salaire médian" value={formatMoney(data.market.salary_mad.median)} foot={`${data.market.salary_mad.count} salaires publiés`} icon={Activity} />
        )}
        <StatCard label="Régions couvertes" value={formatNumber(Object.keys(data.market.by_region).length)} foot="Régions avec annonces actives" icon={MapPin} />
        <StatCard label="Clusters emploi" value={formatNumber(data.clusters.length)} foot="Segmentation offres et profils" icon={ChartNoAxesCombined} accent />
      </div>
      <div className="dashboard-grid">
        <section className="card card-pad">
          <div className="card-title-row"><div><h2 className="card-title">Compétences les plus recherchées</h2><div className="card-subtitle">Fréquence dans les offres du corpus</div></div><ClipboardList size={16} color="#087f78" /></div>
          <SkillBars items={topSkills} />
        </section>
        <section className="card card-pad">
          <div className="card-title-row"><div><h2 className="card-title">Répartition régionale</h2><div className="card-subtitle">Volume d’offres publiées</div></div><MapPin size={16} color="#087f78" /></div>
          <DistributionList items={regions} />
        </section>
      </div>
      <div className="dashboard-grid">
        <section className="card card-pad">
          <div className="card-title-row"><div><h2 className="card-title">Activité par secteur</h2><div className="card-subtitle">Nombre d’offres par domaine</div></div></div>
          {sectors.length ? (
            <div className="chart-box small" aria-label="Graphique de répartition par secteur">
              <ResponsiveContainer width="100%" height="100%">
                <PieChart>
                  <Pie data={sectors} dataKey="value" nameKey="name" innerRadius={55} outerRadius={88} paddingAngle={3}>
                    {sectors.map((sector, index) => <Cell key={sector.name} fill={sectorColors[index % sectorColors.length]} />)}
                  </Pie>
                  <Tooltip formatter={(value) => [`${value} offre(s)`, "Volume"]} />
                </PieChart>
              </ResponsiveContainer>
            </div>
          ) : <EmptyState title="Pas de données sectorielles" text="Les secteurs apparaîtront avec les prochaines offres." />}
          <DistributionList items={sectors.slice(0, 5)} />
        </section>
        <section className="card card-pad">
          <div className="card-title-row"><div><h2 className="card-title">Prévisions de demande</h2><div className="card-subtitle">Projection par tendance linéaire</div></div><ArrowUpRight size={16} color="#087f78" /></div>
          {data.forecast.limitation && <div className="error-banner" style={{ marginTop: 0 }}>{data.forecast.limitation}</div>}
          {forecastSeries.length ? (
            <div className="chart-box small" aria-label="Graphique de prévision de demande de compétences">
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={forecastSeries} margin={{ top: 8, right: 8, left: -20, bottom: 4 }}>
                  <CartesianGrid stroke="#edf1f5" strokeDasharray="3 3" vertical={false} />
                  <XAxis dataKey="month" tick={{ fill: "#8290a1", fontSize: 10 }} axisLine={false} tickLine={false} />
                  <YAxis allowDecimals={false} tick={{ fill: "#8290a1", fontSize: 10 }} axisLine={false} tickLine={false} />
                  <Tooltip />
                  {forecastSkills.map((skill, index) => <Bar key={skill} dataKey={skill} fill={sectorColors[index % sectorColors.length]} radius={[4, 4, 0, 0]} />)}
                </BarChart>
              </ResponsiveContainer>
            </div>
          ) : <EmptyState title="Historique insuffisant" text="La prévision apparaîtra avec des séries mensuelles exploitables." />}
        </section>
      </div>
    </>
  );
}

function AdminPage() {
  const queryClient = useQueryClient();
  const usersQuery = useQuery({ queryKey: ["admin-users"], queryFn: () => apiRequest<Page<User & { active: boolean }>>("/api/v1/admin/users?limit=100") });
  const skillsQuery = useQuery({ queryKey: ["skills"], queryFn: () => apiRequest<Page<{ name: string; aliases: string[]; category: string }>>("/api/v1/skills?limit=100") });
  const [skillName, setSkillName] = useState("");
  const [skillCategory, setSkillCategory] = useState("data");
  const [skillAliases, setSkillAliases] = useState("");
  const [message, setMessage] = useState("");
  const createSkill = useMutation({
    mutationFn: () => apiRequest("/api/v1/admin/skills", {
      method: "POST",
      body: JSON.stringify({ name: skillName, category: skillCategory, aliases: skillAliases.split(",").map((alias) => alias.trim()).filter(Boolean) }),
    }),
    onSuccess: async () => {
      setSkillName(""); setSkillAliases(""); setMessage("Compétence ajoutée au référentiel.");
      await queryClient.invalidateQueries({ queryKey: ["skills"] });
    },
    onError: () => setMessage("La compétence n’a pas pu être ajoutée."),
  });
  const toggleUser = useMutation({
    mutationFn: ({ id, active }: { id: string; active: boolean }) => apiRequest(`/api/v1/admin/users/${encodeURIComponent(id)}`, { method: "PATCH", body: JSON.stringify({ active }) }),
    onSuccess: async () => { await queryClient.invalidateQueries({ queryKey: ["admin-users"] }); },
  });
  return (
    <>
      <PageHeading eyebrow="Administration système" title="Gérez les accès et le référentiel." description="Comptes, activation des utilisateurs et compétences du catalogue." />
      {usersQuery.isError && <QueryError error={usersQuery.error} retry={() => void usersQuery.refetch()} />}
      {skillsQuery.isError && <QueryError error={skillsQuery.error} retry={() => void skillsQuery.refetch()} />}
      {toggleUser.isError && <QueryError error={toggleUser.error} />}
      <section className="card card-pad">
        <div className="card-title-row"><div><h2 className="card-title">Comptes utilisateurs</h2><div className="card-subtitle">Suspendez ou réactivez un compte. Les mots de passe ne sont jamais exposés.</div></div><Users size={17} color="#087f78" /></div>
        {usersQuery.isLoading ? <LoadingPage label="Chargement des comptes…" /> : <div className="table-wrap"><table><thead><tr><th>Compte</th><th>Rôle</th><th>État</th><th>Actions</th></tr></thead><tbody>
          {(usersQuery.data?.items ?? []).map((user) => <tr key={user.id}>
            <td><div className="table-primary">{user.email}</div><div className="table-secondary">{user.id}</div></td>
            <td>{formatRole(user.role)}</td>
            <td><span className={`badge${user.active ? " green" : " amber"}`}>{user.active ? "Actif" : "Suspendu"}</span></td>
            <td><button className="btn btn-secondary" disabled={toggleUser.isPending || user.role === "admin"} onClick={() => toggleUser.mutate({ id: user.id, active: !user.active })}>{user.active ? "Suspendre" : "Réactiver"}</button></td>
          </tr>)}
        </tbody></table></div>}
      </section>
      <section className="card card-pad section-spacer">
        <div className="card-title-row"><div><h2 className="card-title">Référentiel de compétences</h2><div className="card-subtitle">{skillsQuery.data?.total ?? 0} compétences normalisées</div></div><ClipboardList size={17} color="#087f78" /></div>
        <form className="toolbar" onSubmit={(event) => { event.preventDefault(); setMessage(""); createSkill.mutate(); }}>
          <input className="input" value={skillName} onChange={(event) => setSkillName(event.target.value)} placeholder="Nouvelle compétence" required />
          <input className="input" value={skillAliases} onChange={(event) => setSkillAliases(event.target.value)} placeholder="Alias séparés par des virgules" />
          <select className="select" value={skillCategory} onChange={(event) => setSkillCategory(event.target.value)}><option value="data">Data</option><option value="language">Langage</option><option value="framework">Framework</option><option value="database">Base de données</option><option value="cloud_devops">Cloud & DevOps</option><option value="tools">Outils</option><option value="soft_skill">Soft skill</option></select>
          <button className="btn" disabled={createSkill.isPending}><Plus size={14} /> Ajouter</button>
        </form>
        {message && <div className={createSkill.isError ? "error-banner" : "success-banner"}>{message}</div>}
        {skillsQuery.data && <div className="tag-list">{skillsQuery.data.items.slice(0, 60).map((skill) => <span className="badge" key={skill.name} title={`${skill.category} · ${skill.aliases.join(", ")}`}>{skill.name}</span>)}</div>}
      </section>
    </>
  );
}

function SkillBars({ items }: { items: [string, number][] }) {
  const maximum = Math.max(1, ...items.map(([, count]) => count));
  return <div>{items.map(([name, count]) => (
    <div className="skill-row" key={name}>
      <span className="skill-name" title={name}>{name}</span>
      <div className="skill-track"><div className="skill-fill" style={{ width: `${Math.max(3, count / maximum * 100)}%` }} /></div>
      <span className="skill-count">{count}</span>
    </div>
  ))}</div>;
}

function DistributionList({ items }: { items: { name: string; value: number }[] }) {
  const maximum = Math.max(1, ...items.map((item) => item.value));
  return <div>{items.map((item) => (
    <div className="skill-row" key={item.name}>
      <span className="skill-name" title={item.name}>{item.name}</span>
      <div className="skill-track"><div className="skill-fill" style={{ width: `${Math.max(3, item.value / maximum * 100)}%`, background: "linear-gradient(90deg, #7d9de2, #a5b8ee)" }} /></div>
      <span className="skill-count">{item.value}</span>
    </div>
  ))}</div>;
}

function OfferTable({ offers }: { offers: Offer[] }) {
  return (
    <div className="table-wrap"><table>
      <thead><tr><th>Intitulé</th><th>Localisation</th><th>Secteur</th><th>Contrat</th><th>Rémunération</th></tr></thead>
      <tbody>{offers.map((offer) => (
        <tr key={offer.id}>
          <td><div className="table-primary">{offer.title}</div><div className="table-secondary">{offer.company}</div></td>
          <td>{offer.city || "Maroc"}<div className="table-secondary">{offer.region}</div></td>
          <td>{offer.sector || "—"}</td>
          <td><span className="badge">{offer.contract_type || "—"}</span></td>
          <td>{offer.salary_min_mad != null ? `${formatMoney(offer.salary_min_mad)} – ${formatMoney(offer.salary_max_mad)}` : "Non communiqué"}</td>
        </tr>
      ))}</tbody>
    </table></div>
  );
}

function countSkills(offers: Offer[]): [string, number][] {
  const counter = new Map<string, number>();
  offers.forEach((offer) => new Set(offer.skills ?? []).forEach((skill) => counter.set(skill, (counter.get(skill) ?? 0) + 1)));
  return [...counter].sort((a, b) => b[1] - a[1]);
}

function countFields(offers: Offer[], field: "sector" | "region"): Record<string, number> {
  return offers.reduce<Record<string, number>>((accumulator, offer) => {
    const value = offer[field] || "Non spécifié";
    accumulator[value] = (accumulator[value] ?? 0) + 1;
    return accumulator;
  }, {});
}

function estimateMeanSalary(offers: Offer[]): number | null {
  const salaries = offers.flatMap((offer) =>
    offer.salary_min_mad != null && offer.salary_max_mad != null
      ? [(offer.salary_min_mad + offer.salary_max_mad) / 2]
      : [],
  );
  return salaries.length ? salaries.reduce((sum, value) => sum + value, 0) / salaries.length : null;
}

function shortLabel(value: string): string {
  return value.length > 23 ? `${value.slice(0, 21)}…` : value;
}

function formatNumber(value: number): string {
  return new Intl.NumberFormat("fr-MA").format(value);
}

function criterionLabel(value: string): string {
  const labels: Record<string, string> = {
    semantic_similarity: "Sémantique",
    tfidf_similarity: "Texte",
    required_skills: "Compétences obligatoires",
    optional_skills: "Compétences souhaitées",
    experience: "Expérience",
    education: "Études",
    location: "Localisation",
    languages: "Langues",
  };
  return labels[value] ?? value;
}

export default App;
