import os
import resend
from dotenv import load_dotenv
import logging

load_dotenv()
resend.api_key = os.getenv("RESEND_API_KEY")

logger = logging.getLogger(__name__)

def send_appointment_email(to_email: str, subject: str, html_content: str):
    """
    Send a structured appointment notification email using Resend.
    """
    if not resend.api_key:
        logger.warning("[WARN] RESEND_API_KEY not found. Skipping email.")
        return False
    
    try:
        params = {
            "from": "Salon AI <onboarding@resend.dev>", # Default for testing, should be replaced with verified domain
            "to": [to_email],
            "subject": subject,
            "html": html_content,
        }
        
        email = resend.Emails.send(params)
        logger.info(f"[OK] Email sent successfully to {to_email}. ID: {email['id']}")
        return True
    except Exception as e:
        logger.error(f"[FAIL] Failed to send email via Resend: {e}")
        return False

def generate_appointment_html(event_type: str, details: dict):
    """
    Generates a professional HTML template for the appointment notification.
    """
    title = "Appointment Notification"
    color = "#4F46E5" # Indigo
    
    if event_type == "appointment_created":
        title = "New Appointment Booked"
        color = "#10B981" # Green
    elif event_type == "appointment_cancelled":
        title = "Appointment Cancelled"
        color = "#EF4444" # Red
    elif event_type == "appointment_updated":
        title = "Appointment Updated"
        color = "#F59E0B" # Amber

    html = f"""
    <div style="font-family: sans-serif; max-width: 600px; margin: 0 auto; border: 1px solid #e5e7eb; border-radius: 12px; overflow: hidden;">
        <div style="background-color: {color}; padding: 24px; text-align: center; color: white;">
            <h1 style="margin: 0; font-size: 24px;">{title}</h1>
        </div>
        <div style="padding: 32px; color: #1f2937;">
            <p style="font-size: 16px; line-height: 1.5;">Hello Manager,</p>
            <p style="font-size: 16px; line-height: 1.5;">The following appointment event has occurred:</p>
            
            <div style="background-color: #f9fafb; padding: 20px; border-radius: 8px; margin-top: 24px;">
                <table style="width: 100%; border-collapse: collapse;">
                    <tr>
                        <td style="padding: 8px 0; color: #6b7280; font-size: 14px; width: 40%;">Customer</td>
                        <td style="padding: 8px 0; color: #111827; font-weight: 600;">{details.get('customerName', 'N/A')}</td>
                    </tr>
                    <tr>
                        <td style="padding: 8px 0; color: #6b7280; font-size: 14px;">Service</td>
                        <td style="padding: 8px 0; color: #111827; font-weight: 600;">{details.get('service', 'N/A')}</td>
                    </tr>
                    <tr>
                        <td style="padding: 8px 0; color: #6b7280; font-size: 14px;">Time</td>
                        <td style="padding: 8px 0; color: #111827; font-weight: 600;">{details.get('time', 'N/A')}</td>
                    </tr>
                    <tr>
                        <td style="padding: 8px 0; color: #6b7280; font-size: 14px;">Source</td>
                        <td style="padding: 8px 0; color: #111827; font-weight: 600;">{details.get('source', 'Unknown').capitalize()}</td>
                    </tr>
                </table>
            </div>
            
            <div style="margin-top: 32px; text-align: center;">
                <a href="http://localhost:5173/" style="background-color: #4F46E5; color: white; padding: 12px 24px; border-radius: 6px; text-decoration: none; font-weight: 600;">View Dashboard</a>
            </div>
        </div>
        <div style="background-color: #f3f4f6; padding: 16px; text-align: center; color: #9ca3af; font-size: 12px;">
            &copy; 2026 Salon AI Assistant. All rights reserved.
        </div>
    </div>
    """
    return html
