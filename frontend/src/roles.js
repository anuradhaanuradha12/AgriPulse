export const ROLE_LABELS = {
  farmer: "Farmer",
  agronomist: "Agronomist",
  buyer: "Buyer",
  government: "Government officer",
  admin: "Cooperative administrator",
};

/** Landing page for each role after sign-in. */
export const homePath = (role) => ({
  agronomist: "/consultations",
  buyer: "/market",
  government: "/oversight",
  admin: "/admin",
}[role] || "/");

export const isFarmRole = (role) => role === "farmer" || role === "admin";
