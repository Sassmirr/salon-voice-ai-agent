import sys
import re

def refactor():
    filepath = r"c:\Users\Sam\OneDrive\Desktop\salon_voice_agent\app\services\conversation_service.py"
    with open(filepath, 'r', encoding='utf-8') as f:
        content = f.read()

    # 1. Add `await asyncio.to_thread` for all the DB calls.
    # Note: create_appointment gets passed a dictionary, e.g. create_appointment({...})
    # Since regex with nested braces might be tricky, we only replace the specific patterns cautiously.
    db_calls = [
        "get_all_services",
        "get_service_by_name",
        "get_user_appointments",
        "cancel_all_appointments",
        "cancel_specific_appointment",
        "get_available_slots",
        "is_slot_available",
        "create_appointment"
    ]
    
    for call in db_calls:
        # We find instances of call(arg1, arg2...) and replace with await asyncio.to_thread(call, arg1, arg2...)
        # A simple regex for non-nested parens (like function calls without complex dictionaries inside):
        # But wait, create_appointment receives a dictionary. 
        # Better: just replace the exact substrings if possible, or use a robust pattern.
        
        # We can just change `def func()` to `async def func()` and inside `run_booking_flow` use `to_thread` 
        pass

    # Actually, the safest way to refactor python is line by line, detecting and replacing logic.
    lines = content.split('\n')
    new_lines = []
    
    async_funcs = {
        "get_services_spoken", "_get_valid_service_names", "get_prices_spoken", 
        "get_gender_spoken", "_cancel_matched", "_handle_query"
    }

    in_func = False
    for line in lines:
        new_line = line
        
        # 1. Update definitions
        for f in async_funcs:
            if re.match(r'^def ' + f + r'\(', line):
                new_line = new_line.replace('def ', 'async def ')
        
        # 2. Update DB calls wrapped in asyncio.to_thread
        # Simple string replacements for known calls
        new_line = re.sub(r'get_all_services\(\)', r'await asyncio.to_thread(get_all_services)', new_line)
        new_line = re.sub(r'get_user_appointments\((.*?)\)', r'await asyncio.to_thread(get_user_appointments, \1)', new_line)
        new_line = re.sub(r'cancel_all_appointments\((.*?)\)', r'await asyncio.to_thread(cancel_all_appointments, \1)', new_line)
        new_line = re.sub(r'cancel_specific_appointment\((.*?)\)', r'await asyncio.to_thread(cancel_specific_appointment, \1)', new_line)
        new_line = re.sub(r'get_service_by_name\((.*?)\)', r'await asyncio.to_thread(get_service_by_name, \1)', new_line)
        new_line = re.sub(r'is_slot_available\((.*?)\)', r'await asyncio.to_thread(is_slot_available, \1)', new_line)
        new_line = re.sub(r'get_available_slots\((.*?)\)', r'await asyncio.to_thread(get_available_slots, \1)', new_line)
        new_line = re.sub(r'create_appointment\(\{', r'await asyncio.to_thread(create_appointment, {', new_line)

        # 3. Update internal async func calls to have 'await '
        # We only want to add await if it's not already there and if it's an execution call
        for af in async_funcs:
            if af in new_line and 'def ' not in new_line and 'await' not in new_line:
                new_line = re.sub(r'\b' + af + r'\(', 'await ' + af + '(', new_line)

        new_lines.append(new_line)

    with open(filepath, 'w', encoding='utf-8') as f:
        f.write('\n'.join(new_lines))

if __name__ == '__main__':
    refactor()
    print("Refactor complete")
