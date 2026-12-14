export const PRODUCTS = ["PMS", "AGO", "DPK"] as const;
export type ProductCode = (typeof PRODUCTS)[number];

export function productCode(value?: string): ProductCode {
  return value === "AGO" || value === "DPK" ? value : "PMS";
}

export function productLabel(product: ProductCode) {
  if (product === "AGO") return "Diesel (AGO)";
  if (product === "DPK") return "Kerosene (DPK)";
  return "Petrol (PMS)";
}

export function productShortName(product: ProductCode) {
  return product;
}

export function productFuelName(product: ProductCode) {
  if (product === "AGO") return "diesel";
  if (product === "DPK") return "kerosene";
  return "petrol";
}
