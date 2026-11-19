import type { Category, Email, EmailAddress, Priority } from './types'
import { classifyEmail, type RuleInput } from './rules'

const DAY_MS = 86_400_000
const base = new Date()
base.setUTCHours(0, 0, 0, 0)

function at(offsetDays: number, hour = 9, minute = 0): string {
  const d = new Date(base.getTime())
  d.setUTCDate(d.getUTCDate() + offsetDays)
  d.setUTCHours(hour, minute, 0, 0)
  return d.toISOString()
}

function isoDay(offsetDays: number): string {
  return at(offsetDays).slice(0, 10)
}

function label(offsetDays: number): string {
  const d = new Date(base.getTime() + offsetDays * DAY_MS)
  return new Intl.DateTimeFormat('en-GB', {
    day: 'numeric',
    month: 'long',
    year: 'numeric',
    timeZone: 'UTC',
  }).format(d)
}

export interface DemoEmailSeed {
  id: string
  accountId: string
  providerMessageId: string
  threadId: string | null
  from: EmailAddress
  to: EmailAddress[]
  subject: string
  snippet: string
  body: string
  receivedAt: string
  isUnread: boolean
  hasAttachments: boolean
  expected: { category: Category; priority: Priority | null }
}

export const DEMO_ACCOUNT_ID = 'demo-gmail-account'

const ME: EmailAddress = { name: 'Demo Student', address: 'demo.student@smartmail.demo' }

function toMe(): EmailAddress[] {
  return [ME]
}

export const DEMO_SEEDS: DemoEmailSeed[] = [
  /* ----------------------------- Academic (8) ----------------------------- */
  {
    id: 'em-acad-1', accountId: DEMO_ACCOUNT_ID, providerMessageId: 'm-acad-1', threadId: 't-acad-1',
    from: { name: 'Prof. Ananya Rao', address: 'ananya.rao@nitw.ac.in' },
    to: toMe(),
    subject: 'DBMS Assignment 3 submission deadline',
    snippet: 'Please submit your assignment before the deadline.',
    body: `Dear students, the submission deadline for Assignment 3 is ${label(2)}. Submit via the course portal. Late submissions will incur a penalty.`,
    receivedAt: at(-1, 10), isUnread: true, hasAttachments: false,
    expected: { category: 'Academic', priority: 'RED' },
  },
  {
    id: 'em-acad-2', accountId: DEMO_ACCOUNT_ID, providerMessageId: 'm-acad-2', threadId: 't-acad-2',
    from: { name: 'Examination Cell', address: 'exams@university.edu' },
    to: toMe(),
    subject: 'End semester examination schedule released',
    snippet: 'The exam schedule for this semester is now available.',
    body: `The examination schedule has been published. Your first exam is on ${label(4)}. Please check the seating plan on the portal.`,
    receivedAt: at(-2, 8), isUnread: false, hasAttachments: true,
    expected: { category: 'Academic', priority: 'YELLOW' },
  },
  {
    id: 'em-acad-3', accountId: DEMO_ACCOUNT_ID, providerMessageId: 'm-acad-3', threadId: 't-acad-3',
    from: { name: 'Course Portal', address: 'no-reply@coursemate.edu' },
    to: toMe(),
    subject: 'New lecture notes uploaded',
    snippet: 'Week 6 lecture notes are available.',
    body: `Week 6 lecture slides and the course syllabus update have been uploaded to the portal. No action needed.`,
    receivedAt: at(-4, 16), isUnread: false, hasAttachments: false,
    expected: { category: 'Academic', priority: 'GREEN' },
  },
  {
    id: 'em-acad-4', accountId: DEMO_ACCOUNT_ID, providerMessageId: 'm-acad-4', threadId: null,
    from: { name: 'Prof. Meera Iyer', address: 'meera.iyer@college.edu' },
    to: toMe(),
    subject: 'Project viva reschedule',
    snippet: 'The viva has been moved.',
    body: `The project viva is rescheduled to ${label(5)}. Please confirm your slot and prepare your presentation.`,
    receivedAt: at(-1, 12), isUnread: true, hasAttachments: false,
    expected: { category: 'Academic', priority: 'YELLOW' },
  },
  {
    id: 'em-acad-5', accountId: DEMO_ACCOUNT_ID, providerMessageId: 'm-acad-5', threadId: null,
    from: { name: 'Library Services', address: 'library@university.edu' },
    to: toMe(),
    subject: 'Overdue book reminder',
    snippet: 'A borrowed book is overdue.',
    body: `The book "Operating System Concepts" is overdue. Please return it before the deadline to avoid a fine.`,
    receivedAt: at(-5, 11), isUnread: false, hasAttachments: false,
    expected: { category: 'Academic', priority: 'GREEN' },
  },
  {
    id: 'em-acad-6', accountId: DEMO_ACCOUNT_ID, providerMessageId: 'm-acad-6', threadId: null,
    from: { name: 'Prof. R. Nair', address: 'rnair@institute.ac.in' },
    to: toMe(),
    subject: 'Quiz on operating systems — scheduled',
    snippet: 'Prepare for the quiz.',
    body: `There will be a graded quiz on operating systems ${label(4)} covering scheduling and memory management. Attendance is mandatory.`,
    receivedAt: at(-2, 9), isUnread: true, hasAttachments: false,
    expected: { category: 'Academic', priority: 'YELLOW' },
  },
  {
    id: 'em-acad-7', accountId: DEMO_ACCOUNT_ID, providerMessageId: 'm-acad-7', threadId: null,
    from: { name: 'Prof. Kumar', address: 'kumar@university.edu' },
    to: toMe(),
    subject: 'Thesis submission deadline is at the end of the month',
    snippet: 'Discussing the final deadline.',
    body: `As discussed, the final thesis submission deadline is at the end of the month. Let me know if you need an extension.`,
    receivedAt: at(-3, 15), isUnread: false, hasAttachments: false,
    expected: { category: 'Academic', priority: 'GREEN' },
  },
  {
    id: 'em-acad-8', accountId: DEMO_ACCOUNT_ID, providerMessageId: 'm-acad-8', threadId: null,
    from: { name: 'Scholarship Office', address: 'scholarships@university.edu' },
    to: toMe(),
    subject: 'Merit scholarship application open',
    snippet: 'Apply for the merit scholarship.',
    body: `Applications for the merit scholarship are open. The application deadline is ${isoDay(10)}. Submit your marks and recommendation letter.`,
    receivedAt: at(-6, 10), isUnread: false, hasAttachments: false,
    expected: { category: 'Academic', priority: 'GREEN' },
  },

  /* ---------------------------- Job / Career (8) --------------------------- */
  {
    id: 'em-job-1', accountId: DEMO_ACCOUNT_ID, providerMessageId: 'm-job-1', threadId: 't-job-1',
    from: { name: 'Neha Sharma, Talent Acquisition', address: 'neha.sharma@brightstack.io' },
    to: toMe(),
    subject: 'Interview invitation — Software Engineer Intern',
    snippet: 'We would like to schedule your interview.',
    body: `Hi, thank you for applying. We would like to invite you to an interview for the Software Engineer Intern role on ${label(3)} at 11:00. Please confirm your availability.`,
    receivedAt: at(-1, 9), isUnread: true, hasAttachments: false,
    expected: { category: 'Job/Career', priority: 'RED' },
  },
  {
    id: 'em-job-2', accountId: DEMO_ACCOUNT_ID, providerMessageId: 'm-job-2', threadId: null,
    from: { name: 'Arjun Verma', address: 'arjun.verma@techhunters.co' },
    to: toMe(),
    subject: 'Exciting opportunity for a backend role',
    snippet: 'Your profile caught our attention.',
    body: `I'm a recruiter and came across your profile. We have an opening for a backend role. Are you open to a quick call this week?`,
    receivedAt: at(-2, 14), isUnread: true, hasAttachments: false,
    expected: { category: 'Job/Career', priority: 'YELLOW' },
  },
  {
    id: 'em-job-3', accountId: DEMO_ACCOUNT_ID, providerMessageId: 'm-job-3', threadId: null,
    from: { name: 'Careers at NovaSoft', address: 'careers@novasoft.com' },
    to: toMe(),
    subject: 'Update on your application',
    snippet: 'Thank you for your application.',
    body: `Thank you for your application to the graduate program. Your application is under review and we will update you soon.`,
    receivedAt: at(-3, 11), isUnread: false, hasAttachments: false,
    expected: { category: 'Job/Career', priority: 'GREEN' },
  },
  {
    id: 'em-job-4', accountId: DEMO_ACCOUNT_ID, providerMessageId: 'm-job-4', threadId: null,
    from: { name: 'Priya Menon', address: 'priya.menon@datacore.in' },
    to: toMe(),
    subject: 'Interview — please confirm a slot',
    snippet: 'Let us know your availability for an interview.',
    body: `We would like to schedule an interview for the data analyst position. We don't have a fixed date yet. Could you share your available slots this week?`,
    receivedAt: at(-1, 15), isUnread: true, hasAttachments: false,
    expected: { category: 'Job/Career', priority: 'YELLOW' },
  },
  {
    id: 'em-job-5', accountId: DEMO_ACCOUNT_ID, providerMessageId: 'm-job-5', threadId: null,
    from: { name: 'HR, Zenith Labs', address: 'hr@zenithlabs.com' },
    to: toMe(),
    subject: 'Offer letter and next steps',
    snippet: 'We are pleased to share your offer.',
    body: `We are pleased to offer you the position of Junior Developer. Please review the offer letter and respond within 5 days.`,
    receivedAt: at(-1, 18), isUnread: true, hasAttachments: true,
    expected: { category: 'Job/Career', priority: 'RED' },
  },
  {
    id: 'em-job-6', accountId: DEMO_ACCOUNT_ID, providerMessageId: 'm-job-6', threadId: null,
    from: { name: 'Kavya R', address: 'kavya@hiresphere.io' },
    to: toMe(),
    subject: 'Introducing myself — recruiter at HireSphere',
    snippet: 'I help students find internships.',
    body: `Hello, I am a recruiter at HireSphere and I work with students on internship opportunities. I have a role that might interest you.`,
    receivedAt: at(-4, 13), isUnread: false, hasAttachments: false,
    expected: { category: 'Job/Career', priority: 'YELLOW' },
  },
  {
    id: 'em-job-7', accountId: DEMO_ACCOUNT_ID, providerMessageId: 'm-job-7', threadId: null,
    from: { name: 'Hiring Team', address: 'no-reply@jobportal.com' },
    to: toMe(),
    subject: 'Your application was not shortlisted',
    snippet: 'Thank you for applying.',
    body: `Thank you for your application. After careful review we will not be moving forward at this time. We encourage you to apply again.`,
    receivedAt: at(-5, 10), isUnread: false, hasAttachments: false,
    expected: { category: 'Job/Career', priority: 'GREEN' },
  },
  {
    id: 'em-job-8', accountId: DEMO_ACCOUNT_ID, providerMessageId: 'm-job-8', threadId: null,
    from: { name: 'Rahul Das', address: 'rahul.das@cloudpeak.dev' },
    to: toMe(),
    subject: 'Screening call for the internship',
    snippet: 'Shortlisted for a screening call.',
    body: `You have been shortlisted for a screening call. Please book a slot on ${label(8)} using the link. The call will last 30 minutes.`,
    receivedAt: at(-2, 12), isUnread: true, hasAttachments: false,
    expected: { category: 'Job/Career', priority: 'YELLOW' },
  },

  /* --------------------------- Finance / Billing (6) ----------------------- */
  {
    id: 'em-fin-1', accountId: DEMO_ACCOUNT_ID, providerMessageId: 'm-fin-1', threadId: null,
    from: { name: 'HDFC Bank', address: 'statements@hdfcbank.com' },
    to: toMe(),
    subject: 'Your monthly account statement',
    snippet: 'Your statement is attached.',
    body: `Dear customer, your monthly account statement is attached. No action is required. Thank you for banking with us.`,
    receivedAt: at(-6, 7), isUnread: false, hasAttachments: true,
    expected: { category: 'Finance/Billing', priority: 'GREEN' },
  },
  {
    id: 'em-fin-2', accountId: DEMO_ACCOUNT_ID, providerMessageId: 'm-fin-2', threadId: null,
    from: { name: 'Credit Card Services', address: 'billing@citybank.com' },
    to: toMe(),
    subject: 'Payment due — action required',
    snippet: 'Your payment is due soon.',
    body: `Your minimum due amount is past the reminder window. Please make the payment before ${label(2)}. Action required to avoid a late fee.`,
    receivedAt: at(-1, 8), isUnread: true, hasAttachments: false,
    expected: { category: 'Finance/Billing', priority: 'RED' },
  },
  {
    id: 'em-fin-3', accountId: DEMO_ACCOUNT_ID, providerMessageId: 'm-fin-3', threadId: null,
    from: { name: 'CloudHost Invoices', address: 'invoice@cloudhost.com' },
    to: toMe(),
    subject: 'Invoice INV-2043 for your subscription',
    snippet: 'New invoice available.',
    body: `Your invoice for this month is available. The subscription renewal will be billed on ${label(12)}. No action required.`,
    receivedAt: at(-3, 9), isUnread: false, hasAttachments: true,
    expected: { category: 'Finance/Billing', priority: 'GREEN' },
  },
  {
    id: 'em-fin-4', accountId: DEMO_ACCOUNT_ID, providerMessageId: 'm-fin-4', threadId: null,
    from: { name: 'Payment Gateway', address: 'alerts@payflow.com' },
    to: toMe(),
    subject: 'Transaction declined',
    snippet: 'A recent transaction was declined.',
    body: `Your recent transaction of 1,499 was declined. Please update your payment method to continue using the service.`,
    receivedAt: at(-1, 20), isUnread: true, hasAttachments: false,
    expected: { category: 'Finance/Billing', priority: 'RED' },
  },
  {
    id: 'em-fin-5', accountId: DEMO_ACCOUNT_ID, providerMessageId: 'm-fin-5', threadId: null,
    from: { name: 'State Utilities Board', address: 'billing@statepower.in' },
    to: toMe(),
    subject: 'Electricity bill for the current cycle',
    snippet: 'Your bill is ready.',
    body: `Your electricity bill is ready. The payment due date is ${label(6)}. Minimum due applies only after the due date.`,
    receivedAt: at(-4, 7), isUnread: false, hasAttachments: false,
    expected: { category: 'Finance/Billing', priority: 'YELLOW' },
  },
  {
    id: 'em-fin-6', accountId: DEMO_ACCOUNT_ID, providerMessageId: 'm-fin-6', threadId: null,
    from: { name: 'Refunds Team', address: 'refunds@shopmart.com' },
    to: toMe(),
    subject: 'Your refund has been processed',
    snippet: 'A refund was initiated.',
    body: `Your refund of 899 has been processed and credited to your original payment method. No action required.`,
    receivedAt: at(-7, 10), isUnread: false, hasAttachments: false,
    expected: { category: 'Finance/Billing', priority: 'GREEN' },
  },

  /* -------------------------------- Work (4) ------------------------------- */
  {
    id: 'em-work-1', accountId: DEMO_ACCOUNT_ID, providerMessageId: 'm-work-1', threadId: null,
    from: { name: 'Sameer Kulkarni', address: 'sameer.kulkarni@brightstack.io' },
    to: toMe(),
    subject: 'Project standup and sprint review',
    snippet: 'Please review the sprint plan.',
    body: `Reminder: the project standup is tomorrow and the sprint review is on ${label(4)}. Please review the deliverables before the meeting.`,
    receivedAt: at(-1, 9), isUnread: true, hasAttachments: false,
    expected: { category: 'Work', priority: 'YELLOW' },
  },
  {
    id: 'em-work-2', accountId: DEMO_ACCOUNT_ID, providerMessageId: 'm-work-2', threadId: null,
    from: { name: 'Client Success', address: 'success@acmepartners.com' },
    to: toMe(),
    subject: 'Client report shared for review',
    snippet: 'The monthly client report is ready.',
    body: `The client report for this month has been shared. Please review the numbers and share feedback before the next meeting.`,
    receivedAt: at(-3, 15), isUnread: false, hasAttachments: true,
    expected: { category: 'Work', priority: 'GREEN' },
  },
  {
    id: 'em-work-3', accountId: DEMO_ACCOUNT_ID, providerMessageId: 'm-work-3', threadId: null,
    from: { name: 'Project Manager', address: 'pm@softworks.com' },
    to: toMe(),
    subject: 'Deliverable deadline this week',
    snippet: 'The deliverable is due.',
    body: `The project deliverable deadline is this week. Please ensure the report is submitted and the review is scheduled.`,
    receivedAt: at(-2, 11), isUnread: true, hasAttachments: false,
    expected: { category: 'Work', priority: 'YELLOW' },
  },
  {
    id: 'em-work-4', accountId: DEMO_ACCOUNT_ID, providerMessageId: 'm-work-4', threadId: null,
    from: { name: 'Team Ops', address: 'ops@softworks.com' },
    to: toMe(),
    subject: 'Weekly project notes',
    snippet: 'Notes from this week.',
    body: `Sharing the weekly project notes. The sprint went well and there are no blockers. Have a good weekend.`,
    receivedAt: at(-5, 17), isUnread: false, hasAttachments: false,
    expected: { category: 'Work', priority: 'GREEN' },
  },

  /* ----------------------------- Notifications (6) ------------------------- */
  {
    id: 'em-notif-1', accountId: DEMO_ACCOUNT_ID, providerMessageId: 'm-notif-1', threadId: null,
    from: { name: 'ShopMart', address: 'no-reply@shopmart.com' },
    to: toMe(),
    subject: 'Your order has been shipped',
    snippet: 'Your order is on the way.',
    body: `Your order #88213 has been shipped and will be delivered in 3 days. Track your order using the link.`,
    receivedAt: at(-2, 14), isUnread: false, hasAttachments: false,
    expected: { category: 'Notifications', priority: 'GREEN' },
  },
  {
    id: 'em-notif-2', accountId: DEMO_ACCOUNT_ID, providerMessageId: 'm-notif-2', threadId: null,
    from: { name: 'SmartMail Security', address: 'security@smartmail.demo' },
    to: toMe(),
    subject: 'Verification code',
    snippet: 'Use this code to continue.',
    body: `Your verification code is 481920. This code expires in 10 minutes. Do not share it with anyone.`,
    receivedAt: at(-0, 8), isUnread: false, hasAttachments: false,
    expected: { category: 'Notifications', priority: 'GREEN' },
  },
  {
    id: 'em-notif-3', accountId: DEMO_ACCOUNT_ID, providerMessageId: 'm-notif-3', threadId: null,
    from: { name: 'WebMail', address: 'no-reply@webmail.com' },
    to: toMe(),
    subject: 'Reset your password',
    snippet: 'A password reset was requested.',
    body: `A password reset was requested for your account. If this was you, click the link below. If not, ignore this message.`,
    receivedAt: at(-1, 22), isUnread: false, hasAttachments: false,
    expected: { category: 'Notifications', priority: 'GREEN' },
  },
  {
    id: 'em-notif-4', accountId: DEMO_ACCOUNT_ID, providerMessageId: 'm-notif-4', threadId: null,
    from: { name: 'RideEasy', address: 'receipts@rideeasy.com' },
    to: toMe(),
    subject: 'Your trip receipt',
    snippet: 'Thank you for riding with us.',
    body: `Thanks for riding with us. Your receipt for the trip is attached. Total fare: 260. Have a great day.`,
    receivedAt: at(-3, 19), isUnread: false, hasAttachments: true,
    expected: { category: 'Notifications', priority: 'GREEN' },
  },
  {
    id: 'em-notif-5', accountId: DEMO_ACCOUNT_ID, providerMessageId: 'm-notif-5', threadId: null,
    from: { name: 'MediCare Clinic', address: 'appointments@medicareclinic.com' },
    to: toMe(),
    subject: 'Appointment confirmed',
    snippet: 'Your appointment is confirmed.',
    body: `Your appointment with Dr. Nisha is confirmed for ${label(5)} at 4:30 PM. Please arrive 10 minutes early.`,
    receivedAt: at(-2, 13), isUnread: false, hasAttachments: false,
    expected: { category: 'Notifications', priority: 'GREEN' },
  },
  {
    id: 'em-notif-6', accountId: DEMO_ACCOUNT_ID, providerMessageId: 'm-notif-6', threadId: null,
    from: { name: 'Account Alerts', address: 'alerts@securemail.com' },
    to: toMe(),
    subject: 'New sign-in to your account',
    snippet: 'A new device signed in.',
    body: `A new sign-in to your account was detected from an unrecognised device. If this wasn't you, verify your account and secure it now.`,
    receivedAt: at(-1, 7), isUnread: true, hasAttachments: false,
    expected: { category: 'Notifications', priority: 'YELLOW' },
  },

  /* ------------------------------- Personal (5) ---------------------------- */
  {
    id: 'em-per-1', accountId: DEMO_ACCOUNT_ID, providerMessageId: 'm-per-1', threadId: null,
    from: { name: 'Rohan', address: 'rohan.mehta@gmail.com' },
    to: toMe(),
    subject: 'Catching up this weekend?',
    snippet: "It's been a while!",
    body: `Hey, it's been a while. Want to catch up this weekend? Let me know what works for you.`,
    receivedAt: at(-2, 21), isUnread: true, hasAttachments: false,
    expected: { category: 'Personal', priority: 'GREEN' },
  },
  {
    id: 'em-per-2', accountId: DEMO_ACCOUNT_ID, providerMessageId: 'm-per-2', threadId: null,
    from: { name: 'Ananya', address: 'ananya.k@gmail.com' },
    to: toMe(),
    subject: 'Happy birthday!',
    snippet: 'Wishing you a great day.',
    body: `Happy birthday! Hope you have an amazing day. Let's celebrate soon.`,
    receivedAt: at(-1, 6), isUnread: false, hasAttachments: false,
    expected: { category: 'Personal', priority: 'GREEN' },
  },
  {
    id: 'em-per-3', accountId: DEMO_ACCOUNT_ID, providerMessageId: 'm-per-3', threadId: null,
    from: { name: 'Dad', address: 'papa.sharma@outlook.com' },
    to: toMe(),
    subject: 'Call me when you are free',
    snippet: 'Nothing urgent.',
    body: `Nothing urgent, just call me when you are free. We can plan the trip.`,
    receivedAt: at(-3, 20), isUnread: false, hasAttachments: false,
    expected: { category: 'Personal', priority: 'GREEN' },
  },
  {
    id: 'em-per-4', accountId: DEMO_ACCOUNT_ID, providerMessageId: 'm-per-4', threadId: null,
    from: { name: 'Sneha', address: 'sneha.rao@yahoo.com' },
    to: toMe(),
    subject: 'Photos from the trip',
    snippet: 'Sharing the photos.',
    body: `I finally sorted the photos from our trip. Sending them over. Hope you like them!`,
    receivedAt: at(-4, 18), isUnread: false, hasAttachments: true,
    expected: { category: 'Personal', priority: 'GREEN' },
  },
  {
    id: 'em-per-5', accountId: DEMO_ACCOUNT_ID, providerMessageId: 'm-per-5', threadId: null,
    from: { name: 'Vihaan', address: 'vihaan.dev@proton.me' },
    to: toMe(),
    subject: 'Study group tonight?',
    snippet: 'Are you joining?',
    body: `A few of us are meeting for a study group tonight. Are you joining? Let's catch up before the exam.`,
    receivedAt: at(-0, 12), isUnread: true, hasAttachments: false,
    expected: { category: 'Personal', priority: 'GREEN' },
  },

  /* ------------------------------ Promotions (5) --------------------------- */
  {
    id: 'em-promo-1', accountId: DEMO_ACCOUNT_ID, providerMessageId: 'm-promo-1', threadId: null,
    from: { name: 'FashionHub', address: 'deals@fashionhub.com' },
    to: toMe(),
    subject: 'Flash Sale: 40% off everything',
    snippet: 'Huge discounts this week.',
    body: `Flash sale is live! Shop now and save up to 40%. Use promo code SAVE40. Limited time offer. Unsubscribe from these emails.`,
    receivedAt: at(-1, 10), isUnread: false, hasAttachments: false,
    expected: { category: 'Promotions', priority: null },
  },
  {
    id: 'em-promo-2', accountId: DEMO_ACCOUNT_ID, providerMessageId: 'm-promo-2', threadId: null,
    from: { name: 'TechBazaar', address: 'offers@techbazaar.com' },
    to: toMe(),
    subject: 'Best price on laptops this week only',
    snippet: 'Deals on electronics.',
    body: `Exclusive offer: discount on laptops and accessories. Get free shipping on orders above 999. Shop now. Unsubscribe.`,
    receivedAt: at(-3, 11), isUnread: false, hasAttachments: false,
    expected: { category: 'Promotions', priority: null },
  },
  {
    id: 'em-promo-3', accountId: DEMO_ACCOUNT_ID, providerMessageId: 'm-promo-3', threadId: null,
    from: { name: 'Foodie', address: 'promo@foodieapp.com' },
    to: toMe(),
    subject: 'Get 50% off your next order',
    snippet: 'A tasty deal for you.',
    body: `Use coupon FOODIE50 for a 50% off deal on your next order. Limited time only. Order now. Unsubscribe.`,
    receivedAt: at(-2, 13), isUnread: false, hasAttachments: false,
    expected: { category: 'Promotions', priority: null },
  },
  {
    id: 'em-promo-4', accountId: DEMO_ACCOUNT_ID, providerMessageId: 'm-promo-4', threadId: null,
    from: { name: 'TravelMate', address: 'offers@travelmate.com' },
    to: toMe(),
    subject: 'Exclusive offer: book your next trip',
    snippet: 'Save on your next holiday.',
    body: `Exclusive offer for you: save up to 30% on your next booking. Use promo code TRAVEL30. Offer ends soon. Unsubscribe.`,
    receivedAt: at(-4, 9), isUnread: false, hasAttachments: false,
    expected: { category: 'Promotions', priority: null },
  },
  {
    id: 'em-promo-5', accountId: DEMO_ACCOUNT_ID, providerMessageId: 'm-promo-5', threadId: null,
    from: { name: 'GadgetZone', address: 'deals@gadgetzone.com' },
    to: toMe(),
    subject: 'Clearance sale on accessories',
    snippet: 'Big savings.',
    body: `Clearance sale! Huge discount on all accessories. Buy now and save. Limited time deal. Unsubscribe.`,
    receivedAt: at(-6, 12), isUnread: false, hasAttachments: false,
    expected: { category: 'Promotions', priority: null },
  },

  /* ------------------------------ Newsletters (4) -------------------------- */
  {
    id: 'em-news-1', accountId: DEMO_ACCOUNT_ID, providerMessageId: 'm-news-1', threadId: null,
    from: { name: 'The Daily Byte', address: 'newsletter@dailybyte.io' },
    to: toMe(),
    subject: 'Weekly Digest: Issue #42',
    snippet: 'Tech news in 5 minutes.',
    body: `Welcome to this week's digest. Top stories in technology, product and engineering. Unsubscribe at any time.`,
    receivedAt: at(-1, 6), isUnread: false, hasAttachments: false,
    expected: { category: 'Newsletters', priority: null },
  },
  {
    id: 'em-news-2', accountId: DEMO_ACCOUNT_ID, providerMessageId: 'm-news-2', threadId: null,
    from: { name: 'DevWeekly', address: 'weekly@devweekly.dev' },
    to: toMe(),
    subject: 'DevWeekly roundup',
    snippet: 'This week in developer news.',
    body: `Here's your weekly roundup of developer news and tutorials. Unsubscribe from this newsletter.`,
    receivedAt: at(-5, 7), isUnread: false, hasAttachments: false,
    expected: { category: 'Newsletters', priority: null },
  },
  {
    id: 'em-news-3', accountId: DEMO_ACCOUNT_ID, providerMessageId: 'm-news-3', threadId: null,
    from: { name: 'Campus Bulletin', address: 'bulletin@university.edu' },
    to: toMe(),
    subject: 'Campus newsletter — events this month',
    snippet: 'Upcoming campus events.',
    body: `Check out the campus newsletter for events this month. This is a bulletin from the student affairs office. Unsubscribe.`,
    receivedAt: at(-4, 8), isUnread: false, hasAttachments: false,
    expected: { category: 'Newsletters', priority: null },
  },
  {
    id: 'em-news-4', accountId: DEMO_ACCOUNT_ID, providerMessageId: 'm-news-4', threadId: null,
    from: { name: 'FinTech Insights', address: 'digest@fintechinsights.com' },
    to: toMe(),
    subject: 'FinTech digest: weekly update',
    snippet: 'Your weekly fintech update.',
    body: `Your weekly update on fintech. This digest covers payments, banking and regulation. Unsubscribe here.`,
    receivedAt: at(-6, 6), isUnread: false, hasAttachments: false,
    expected: { category: 'Newsletters', priority: null },
  },

  /* -------------------------------- Spam (4) ------------------------------- */
  {
    id: 'em-spam-1', accountId: DEMO_ACCOUNT_ID, providerMessageId: 'm-spam-1', threadId: null,
    from: { name: 'Lucky Draw', address: 'winner@luckydraw.biz' },
    to: toMe(),
    subject: 'You have won a cash prize!',
    snippet: 'Claim your prize now.',
    body: `Congratulations! You have won a cash prize. Click to claim your prize now. This is a limited lucky winner offer.`,
    receivedAt: at(-2, 4), isUnread: false, hasAttachments: false,
    expected: { category: 'Spam', priority: null },
  },
  {
    id: 'em-spam-2', accountId: DEMO_ACCOUNT_ID, providerMessageId: 'm-spam-2', threadId: null,
    from: { name: 'Home Income', address: 'offer@homeincome.cc' },
    to: toMe(),
    subject: 'Earn money from home',
    snippet: 'No experience needed.',
    body: `Earn money from home with no credit check. Guaranteed loan and earn extra cash daily. Double your income now.`,
    receivedAt: at(-3, 3), isUnread: false, hasAttachments: false,
    expected: { category: 'Spam', priority: null },
  },
  {
    id: 'em-spam-3', accountId: DEMO_ACCOUNT_ID, providerMessageId: 'm-spam-3', threadId: null,
    from: { name: 'PharmaPlus', address: 'sales@pharmaplus.top' },
    to: toMe(),
    subject: 'Miracle cure available now',
    snippet: 'Order today.',
    body: `A miracle supplement is available. Risk free and guaranteed. Order now and get a free bonus.`,
    receivedAt: at(-5, 2), isUnread: false, hasAttachments: false,
    expected: { category: 'Spam', priority: null },
  },
  {
    id: 'em-spam-4', accountId: DEMO_ACCOUNT_ID, providerMessageId: 'm-spam-4', threadId: null,
    from: { name: 'Stock Alerts', address: 'tips@fastmoney.xyz' },
    to: toMe(),
    subject: 'Penny stock to double this week',
    snippet: 'Act fast.',
    body: `Our penny stock pick will double your income. This pre-approved opportunity is guaranteed. Act now, risk free.`,
    receivedAt: at(-7, 5), isUnread: false, hasAttachments: false,
    expected: { category: 'Spam', priority: null },
  },

  /* --------------------------- Suspected Phishing (4) ---------------------- */
  {
    id: 'em-phish-1', accountId: DEMO_ACCOUNT_ID, providerMessageId: 'm-phish-1', threadId: null,
    from: { name: 'PayPal Security', address: 'security@paypal-verify.info' },
    to: toMe(),
    subject: 'Your account will be suspended',
    snippet: 'Verify your account immediately.',
    body: `Dear customer, we detected unusual activity. Your account will be suspended. Verify your account immediately by confirming your password at the link below.`,
    receivedAt: at(-1, 3), isUnread: false, hasAttachments: false,
    expected: { category: 'Suspected Phishing', priority: null },
  },
  {
    id: 'em-phish-2', accountId: DEMO_ACCOUNT_ID, providerMessageId: 'm-phish-2', threadId: null,
    from: { name: 'HDFC Bank Alerts', address: 'hdfcbank.alerts@gmail.com' },
    to: toMe(),
    subject: 'Confirm your identity to avoid suspension',
    snippet: 'Immediate action required.',
    body: `Dear member, to avoid suspension please confirm your identity and update your billing. Share your OTP to verify your account immediately.`,
    receivedAt: at(-2, 5), isUnread: true, hasAttachments: false,
    expected: { category: 'Suspected Phishing', priority: null },
  },
  {
    id: 'em-phish-3', accountId: DEMO_ACCOUNT_ID, providerMessageId: 'm-phish-3', threadId: null,
    from: { name: 'Apple Support', address: 'support@apple-id-secure.com' },
    to: toMe(),
    subject: 'Unusual sign-in — verify now',
    snippet: 'Your Apple ID is locked.',
    body: `Your account has been locked due to an unauthorized login. Sign in to verify and click the link below to confirm your account immediately.`,
    receivedAt: at(-3, 4), isUnread: false, hasAttachments: false,
    expected: { category: 'Suspected Phishing', priority: null },
  },
  {
    id: 'em-phish-4', accountId: DEMO_ACCOUNT_ID, providerMessageId: 'm-phish-4', threadId: null,
    from: { name: 'Rewards', address: 'rewards@getrewards.info' },
    to: toMe(),
    subject: 'Security Alert: Verify your account to claim reward',
    snippet: 'Confirm to receive your reward.',
    body: `Your account needs verification to receive your reward. Verify your account today to claim it.`,
    receivedAt: at(-4, 6), isUnread: false, hasAttachments: false,
    expected: { category: 'Suspected Phishing', priority: null },
  },

  /* --------------------------- Ambiguous / review (3) ---------------------- */
  {
    id: 'em-other-1', accountId: DEMO_ACCOUNT_ID, providerMessageId: 'm-other-1', threadId: null,
    from: { name: 'Notifications', address: 'hello@strangedomain.co' },
    to: toMe(),
    subject: 'Important',
    snippet: 'Please review.',
    body: `Please see the details and get back to us if required.`,
    receivedAt: at(-2, 8), isUnread: false, hasAttachments: false,
    expected: { category: 'Other', priority: 'GREEN' },
  },
  {
    id: 'em-other-2', accountId: DEMO_ACCOUNT_ID, providerMessageId: 'm-other-2', threadId: null,
    from: { name: 'Events Desk', address: 'events@nebulaworks.net' },
    to: toMe(),
    subject: 'Save the date',
    snippet: 'An event is coming up.',
    body: `Something is happening soon. We will share the exact schedule sometime. Keep an eye out.`,
    receivedAt: at(-1, 16), isUnread: false, hasAttachments: false,
    expected: { category: 'Other', priority: 'GREEN' },
  },
  {
    id: 'em-other-3', accountId: DEMO_ACCOUNT_ID, providerMessageId: 'm-other-3', threadId: null,
    from: { name: 'Unknown Sender', address: 'contact@mysterybox.net' },
    to: toMe(),
    subject: 'Regarding our earlier conversation',
    snippet: 'Following up.',
    body: `Following up on our earlier conversation. Let me know how you would like to proceed.`,
    receivedAt: at(-3, 14), isUnread: false, hasAttachments: false,
    expected: { category: 'Other', priority: 'GREEN' },
  },
]

function toRuleInput(seed: DemoEmailSeed): RuleInput {
  return {
    from: seed.from,
    to: seed.to,
    subject: seed.subject,
    snippet: seed.snippet,
    body: seed.body,
    receivedAt: seed.receivedAt,
    hasAttachments: seed.hasAttachments,
  }
}

export const DEMO_EMAILS: Email[] = DEMO_SEEDS.map((seed) => ({
  id: seed.id,
  accountId: seed.accountId,
  providerMessageId: seed.providerMessageId,
  threadId: seed.threadId,
  from: seed.from,
  to: seed.to,
  subject: seed.subject,
  snippet: seed.snippet,
  body: seed.body,
  receivedAt: seed.receivedAt,
  isUnread: seed.isUnread,
  hasAttachments: seed.hasAttachments,
  classification: classifyEmail(toRuleInput(seed), seed.receivedAt),
}))

export const DEMO_REFERENCE_DATE = base.toISOString()
