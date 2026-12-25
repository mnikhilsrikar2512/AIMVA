// Sample pages made with AIMVA's own page builder (public/samples). The businesses and people are examples.
// To refresh the screenshots after the builder changes, rebuild them from the same briefs (see scripts/make_samples.py).
// tall and wide: height / width of the full-page screenshots on a phone ({key}-full.webp) and a laptop ({key}-wide.webp),
// so each screen can scroll its page to the end.
export const SAMPLES = [
  {
    key: "cafe", tall: 9.615, wide: 2.72, kind: "Tiffin centre", business: "Annapurna Tiffins", layout: "Café design", place: "Indiranagar, Bengaluru",
    lead: { name: "Fatima S.", initial: "F", note: "Two ghee dosas for pickup", score: 72, tint: "#7c2d12" },
  },
  {
    key: "salon", tall: 8.421, wide: 2.664, kind: "Beauty salon", business: "Green Leaf Unisex Salon", layout: "Salon design", place: "Baner, Pune",
    lead: { name: "Neha P.", initial: "N", note: "Bridal trial next Sunday", score: 84, tint: "#166534" },
  },
  {
    key: "dental", tall: 9.252, wide: 2.671, kind: "Dental clinic", business: "Smile Studio Dental", layout: "Clinic design", place: "Jubilee Hills, Hyderabad",
    lead: { name: "Lakshmi R.", initial: "L", note: "Asked about the free check-up", score: 78, tint: "#a35700" },
  },
  {
    key: "fitness", tall: 7.804, wide: 2.117, kind: "Fitness studio", business: "Stride Fitness Studio", layout: "Gym design", place: "Adyar, Chennai",
    lead: { name: "Vikram S.", initial: "V", note: "Free trial, 7 am batch", score: 79, tint: "#9a3412" },
  },
  {
    key: "coaching", tall: 7.4, wide: 1.915, kind: "Coaching institute", business: "Vidya Coaching Centre", layout: "Classroom design", place: "Vijayawada",
    lead: { name: "Kiran T.", initial: "K", note: "Demo class for class 11, evenings", score: 81, tint: "#134e5e" },
  },
  {
    key: "homes", tall: 6.742, wide: 1.77, kind: "Real estate", business: "Skyline Homes", layout: "Showcase layout", place: "Whitefield, Bengaluru",
    lead: { name: "Arjun M.", initial: "A", note: "Wants a site visit on Saturday", score: 86, tint: "#0b6b67" },
  },
];

export const sampleImg = (key, size) => `/samples/${key}-${size}.webp`;
export const sampleUrl = (key) => `/samples/${key}.html`;
