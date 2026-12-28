"""Bilingual installed wizard: fixed argv, responsive authentication, no data deletion."""
import os,pathlib,pwd,queue,subprocess,sys,threading
sys.dont_write_bytecode=True
CODE=pathlib.Path('/usr/lib/gutochat')
if os.geteuid()==0:raise SystemExit('USE_ORDINARY_DESKTOP_ACCOUNT')
sys.path.insert(0,str(CODE))
from setup_model import TEXT,command,outcome,radio_command,RADIO_POWERS,RADIO_AIR_SPEEDS,REGIONS,REGION_FREQUENCIES
import clock_step_guard
import dialog_guard
import tkinter as tk
from tkinter import ttk,messagebox

def installed_region(root=pathlib.Path('/etc/gutochat')):
    """REGION258 R4: the region of an existing setup (Base first); EU868 when none is set or it cannot be read."""
    import region
    for role in ('base','field'):
        try:
            if (root/role/region.FILE).exists():return region.read(root/role)
        except (OSError,ValueError):pass
    return region.DEFAULT

class Wizard(tk.Tk):
    def __init__(self):
        super().__init__();clock_step_guard.install(self);dialog_guard.install(self)
        self.language=tk.StringVar(self,value='nb');self.role=tk.StringVar(self,value='base')
        self.frequency=tk.StringVar(self,value='868');self.power=tk.StringVar(self,value='13');self.air_speed=tk.StringVar(self,value='2400')
        self.region=tk.StringVar(self,value=installed_region());self.frequency.set(REGION_FREQUENCIES[self.region.get()][0])  # REGION258 R4
        self.active=False;self.results=queue.Queue();self.controls=[]
        self.frame=ttk.Frame(self,padding=22);self.frame.pack(fill='both',expand=True)
        self.protocol('WM_DELETE_WINDOW',self.close);self.resizable(False,False);self.render()
    def render(self):
        for child in self.frame.winfo_children():child.destroy()
        self.controls=[];words=TEXT[self.language.get()];self.title(words['title'])
        ttk.Label(self.frame,text=words['title'],font=('Arial',16,'bold')).pack(anchor='w',pady=(0,16))
        bar=ttk.Frame(self.frame);bar.pack(fill='x')
        ttk.Label(bar,text=words['language']).pack(side='left')
        for label,value in [('Norsk','nb'),('English','en')]:
            control=ttk.Radiobutton(bar,text=label,value=value,variable=self.language,command=self.render)
            control.pack(side='left',padx=12);self.controls.append(control)
        ttk.Label(self.frame,text=words['role']).pack(anchor='w',pady=(16,0))
        for role in ('base','field'):
            control=ttk.Radiobutton(self.frame,text=role.capitalize(),value=role,variable=self.role)
            control.pack(anchor='w');self.controls.append(control)
        ttk.Label(self.frame,text=words['region']).pack(anchor='w',pady=(16,0))  # REGION258 R4
        for name in REGIONS:
            control=ttk.Radiobutton(self.frame,text=name,value=name,variable=self.region,command=self.region_changed)
            control.pack(anchor='w');self.controls.append(control)
        ttk.Label(self.frame,text=words['region_help'],wraplength=640).pack(anchor='w')
        for key in ('scope','help'):
            ttk.Label(self.frame,text=words[key],wraplength=640).pack(anchor='w',pady=(16,0))
        bar=ttk.Frame(self.frame);bar.pack(fill='x',pady=(20,14))
        for action in ('install','resume','deactivate'):
            control=ttk.Button(bar,text=words[action],command=lambda a=action:self.run_action(a))
            control.pack(side='left',padx=(0,8));self.controls.append(control)
        box=ttk.LabelFrame(self.frame,text=words['radio_title'],padding=10);box.pack(fill='x',pady=(0,14))
        ttk.Label(box,text=words['radio_help'],wraplength=620).grid(row=0,column=0,columnspan=4,sticky='w',pady=(0,8))
        for column,(key,variable,values,state) in enumerate([('frequency',self.frequency,REGION_FREQUENCIES[self.region.get()],'normal'),
                ('power',self.power,tuple(str(v) for v in RADIO_POWERS),'readonly'),
                ('air_speed',self.air_speed,tuple(str(v) for v in RADIO_AIR_SPEEDS),'readonly')]):
            ttk.Label(box,text=words[key]).grid(row=1,column=column,sticky='w',padx=(0,12))
            control=ttk.Combobox(box,textvariable=variable,values=values,width=10,state=state)
            control.grid(row=2,column=column,sticky='w',padx=(0,12));self.controls.append(control)
        buttons=ttk.Frame(box);buttons.grid(row=3,column=0,columnspan=4,sticky='w',pady=(10,0))
        for on in (True,False):
            control=ttk.Button(buttons,text=words['radio_on' if on else 'radio_off'],command=lambda o=on:self.run_radio(o))
            control.pack(side='left',padx=(0,8));self.controls.append(control)
        self.status=tk.StringVar(self,value=words['idle'])
        ttk.Label(self.frame,textvariable=self.status,wraplength=640).pack(anchor='w')
        control=ttk.Button(self.frame,text=words['close'],command=self.close)
        control.pack(anchor='e',pady=(14,0));self.controls.append(control)
    def region_changed(self):
        """REGION258 R4: the frequency list follows the region; a frequency outside it is replaced."""
        if self.frequency.get() not in REGION_FREQUENCIES[self.region.get()]:self.frequency.set(REGION_FREQUENCIES[self.region.get()][0])
        self.render()
    def close(self):
        if not self.active:self.destroy()
    def run_action(self,action):
        if self.active:return
        language=self.language.get();role=self.role.get();words=TEXT[language]
        if not messagebox.askokcancel(words['title'],words['confirm'].format(action=words[action],role=role.capitalize()),parent=self):return
        self.execute(command(action,role,language,pwd.getpwuid(os.getuid()).pw_name,self.region.get() if action=='install' else None),language)
    def run_radio(self,on):
        if self.active:return
        language=self.language.get();role=self.role.get();words=TEXT[language]
        try:
            values={key:int(getattr(self,key).get().strip()) for key in ('frequency','power','air_speed')}
            args=radio_command(role,on,**values)
        except ValueError:
            messagebox.showerror(words['title'],words['radio_values'],parent=self);return
        question=words['radio_confirm_on' if on else 'radio_confirm_off'].format(role=role.capitalize(),**values)
        if not messagebox.askokcancel(words['title'],question,parent=self):return
        self.execute(args,language)
    def execute(self,args,language):
        words=TEXT[language]
        try:process=subprocess.Popen(args,stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,text=True)
        except OSError:
            messagebox.showerror(words['title'],words['auth'],parent=self);return
        self.active=True
        for control in self.controls:control.configure(state='disabled')
        self.status.set(words['busy'])
        def collect():
            try:
                stdout,_=process.communicate();self.results.put((process.returncode,stdout))
            except Exception:self.results.put((1,''))
        threading.Thread(target=collect,daemon=True).start()
        def poll():
            try:code,stdout=self.results.get_nowait()
            except queue.Empty:self.after(150,poll);return
            self.active=False
            for control in self.controls:control.configure(state='normal')
            success,explanation=outcome(code,stdout,language);self.status.set(explanation)
            show=messagebox.showinfo if success else messagebox.showerror
            show(words['title'],explanation,parent=self)
        self.after(150,poll)

if __name__=='__main__':Wizard().mainloop()
