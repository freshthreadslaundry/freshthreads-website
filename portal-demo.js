// Entirely fictional fixtures. Amounts are integer paise; dates are ISO calendar dates.
export const demoAccount = {
  timeSaved: { policyVersion: 'active-effort-v2', period: 'All time', invoiceCount: 4, totalMinutes: 195, bookedServices: ['steamIron', 'washFold', 'washIron', 'shoeCare', 'dryCare'], completedServices: ['steamIron', 'washIron', 'shoeCare', 'dryCare'], services: [
    { key: 'steamIron', label: 'Steam ironing', unit: 'items', quantity: 30, minutesPerUnit: 3, minutes: 90 },
    { key: 'washFold', label: 'Wash & fold', unit: 'kg', quantity: 5, minutesPerUnit: 6, minutes: 30 },
    { key: 'washIron', label: 'Wash & iron', unit: 'kg', quantity: 4, minutesPerUnit: 15, minutes: 60 },
    { key: 'shoeCare', label: 'Shoe cleaning', unit: 'service units', quantity: 1, minutesPerUnit: 15, minutes: 15 }
  ] },
  customer: { name: 'Sample customer', phone: '+91 ••••• ••210' }, walletCredit: 125000,
  invoices: [
    { id: 'sample-1042', number: 'SAMPLE-1042', date: '2026-12-10', deliveryDate: '2026-12-13', cancelled: false,
      items: [{ service: 'Wash & fold', description: 'Everyday laundry', quantity: 5, unit: 'kg', rate: 8500, total: 42500 },
        { service: 'Steam ironing', description: 'Shirts', quantity: 10, unit: 'items', rate: 1500, total: 15000 }],
      subtotal: 57500, discount: 0, expressCharge: 0, invoiceTotal: 57500, walletUsed: 0, advancePaid: 10000, otherPayments: 0, amountDue: 47500 },
    { id: 'sample-1038', number: 'SAMPLE-1038', date: '2026-12-07', deliveryStatus: 'Delivered', deliveryDate: '2026-12-10', cancelled: false,
      items: [{ service: 'Dry cleaning', description: 'Silk saree', quantity: 1, unit: 'item', rate: 35000, total: 35000 },
        { service: 'Shoe cleaning', description: 'Canvas shoes', quantity: 1, unit: 'pair', rate: 30000, total: 30000 }],
      subtotal: 65000, discount: 5000, expressCharge: 0, invoiceTotal: 60000, walletUsed: 20000, advancePaid: 0, otherPayments: 0, amountDue: 40000 },
    { id: 'sample-1026', number: 'SAMPLE-1026', date: '2026-11-29', deliveryStatus: 'Delivered', deliveryDate: '2026-12-02', cancelled: false,
      items: [{ service: 'Wash & iron', description: 'Everyday laundry', quantity: 4, unit: 'kg', rate: 12000, total: 48000 }],
      subtotal: 48000, discount: 0, expressCharge: 0, invoiceTotal: 48000, walletUsed: 48000, advancePaid: 0, otherPayments: 0, amountDue: 0 },
    { id: 'sample-1011', number: 'SAMPLE-1011', date: '2026-11-20', deliveryStatus: 'Delivered', deliveryDate: '2026-11-23', cancelled: false,
      items: [{ service: 'Steam ironing', description: 'Shirts and trousers', quantity: 20, unit: 'items', rate: 1500, total: 30000 }],
      subtotal: 30000, discount: 0, expressCharge: 10000, invoiceTotal: 40000, walletUsed: 0, advancePaid: 10000, otherPayments: 30000, amountDue: 0 },
    { id: 'sample-1004', number: 'SAMPLE-1004', date: '2026-11-15', deliveryDate: '2026-11-18', cancelled: true,
      items: [{ service: 'Dry cleaning', description: 'Blazer', quantity: 1, unit: 'item', rate: 40000, total: 40000 }],
      subtotal: 40000, discount: 0, expressCharge: 0, invoiceTotal: 40000, walletUsed: 0, advancePaid: 0, otherPayments: 0, amountDue: 0 }
  ]
};
