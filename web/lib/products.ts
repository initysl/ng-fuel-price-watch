export const PRODUCTS = ["PMS", "AGO"] as const;
export type ProductCode = (typeof PRODUCTS)[number];

export function productCode(value?: string): ProductCode {
  return value === "AGO" ? "AGO" : "PMS";
}

export function productLabel(product: ProductCode) {
  return product === "AGO" ? "Diesel (AGO)" : "Petrol (PMS)";
}

export function productShortName(product: ProductCode) {
  return product === "AGO" ? "AGO" : "PMS";
}

export function productFuelName(product: ProductCode) {
  return product === "AGO" ? "diesel" : "petrol";
}
