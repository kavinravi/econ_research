"""Render the harvest-only conceptual diagram; no probabilities are fitted."""
from pathlib import Path
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.patches import FancyArrowPatch, FancyBboxPatch

HERE=Path(__file__).resolve().parent
fig, ax=plt.subplots(figsize=(10,2.35))
ax.set(xlim=(0,10),ylim=(0,2.5))
ax.axis('off')
nodes=[('Rainfall anomaly',True),('Kharif rice output',True),
       ('Farm income & wages',False),('PhonePe transactions',True)]
xs=[.1,2.55,5,7.45]
ax.text(.1,2.16,'Harvest pathway',fontsize=20,weight='bold',color='#183044')
for x,(name,measured) in zip(xs,nodes):
    ax.add_patch(FancyBboxPatch((x,1.0),2.15,.58,boxstyle='round,pad=.025',
        linewidth=1.35,facecolor='#E4F4F1' if measured else 'white',
        edgecolor='#007A73' if measured else '#415865',linestyle='-' if measured else '--'))
    ax.text(x+1.075,1.29,name,ha='center',va='center',fontsize=11,weight='bold',color='#183044')
for a,b in zip(xs,xs[1:]):
    ax.add_patch(FancyArrowPatch((a+2.18,1.29),(b-.02,1.29),arrowstyle='-|>',
                   mutation_scale=13,color='#415865'))
ax.text(.1,.45,'Filled = measured; dashed = unmeasured. Hypothesized arrows only; no probabilities fitted.',
        fontsize=10,color='#415865')
fig.subplots_adjust(.04,.07,.98,.98)
fig.savefig(HERE/'bihar_bayesian_network.png',dpi=190,facecolor='white')
