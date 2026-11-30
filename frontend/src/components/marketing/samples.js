// Sample pages made with AIMVA's own page builder (public/samples). The businesses and people are examples.
// To refresh the screenshots after the builder changes, rebuild them from the same briefs (see docs/LANDING.md).
// tall: height / width of the full-page screenshot ({key}-full.webp), so the phone can scroll it to the end.
export const SAMPLES = [
  {
    key: "homes", tall: 6.667, kind: "Real estate", business: "Skyline Homes", layout: "Showcase layout · Editorial finish", place: "Whitefield, Bengaluru",
    lead: { name: "Arjun M.", initial: "A", note: "Wants a site visit on Saturday", score: 86, tint: "#0b6b67" },
  },
  {
    key: "dental", tall: 6.667, kind: "Dental clinic", business: "Smile Studio Dental", layout: "Clinic design · Soft finish", place: "Jubilee Hills, Hyderabad",
    lead: { name: "Lakshmi R.", initial: "L", note: "Asked about the free check-up", score: 78, tint: "#a35700" },
  },
  {
    key: "coaching", tall: 6.667, kind: "Coaching institute", business: "Vidya Coaching Centre", layout: "Classroom design · Aurora finish", place: "Vijayawada",
    lead: { name: "Kiran T.", initial: "K", note: "Demo class for class 11, evenings", score: 81, tint: "#134e5e" },
  },
  {
    key: "cafe", tall: 6.667, kind: "Tiffin centre", business: "Annapurna Tiffins", layout: "Café design · Retro finish", place: "Indiranagar, Bengaluru",
    lead: { name: "Fatima S.", initial: "F", note: "Two ghee dosas for pickup", score: 72, tint: "#7c2d12" },
  },
  {
    key: "salon", tall: 6.667, kind: "Beauty salon", business: "Green Leaf Unisex Salon", layout: "Salon design · Glass finish", place: "Baner, Pune",
    lead: { name: "Neha P.", initial: "N", note: "Bridal trial next Sunday", score: 84, tint: "#166534" },
  },
  {
    key: "fitness", tall: 6.667, kind: "Fitness studio", business: "Stride Fitness Studio", layout: "Gym design · Bold finish", place: "Adyar, Chennai",
    lead: { name: "Vikram S.", initial: "V", note: "Free trial, 7 am batch", score: 79, tint: "#9a3412" },
  },
];

export const sampleImg = (key, size) => `/samples/${key}-${size}.webp`;
export const sampleUrl = (key) => `/samples/${key}.html`;
