# ImpactSeverityBreakdown

One severity row of the impact report (fixed critical/major/minor order; zero rows are included so the shape is always complete).

## Properties

Name | Type | Description | Notes
------------ | ------------- | ------------- | -------------
**cost_usd** | **float** |  | 
**downtime_minutes** | **float** |  | 
**incident_count** | **int** |  | 
**severity** | **str** |  | 
**sla_penalty_usd** | **float** |  | 
**total_usd** | **float** |  | 

## Example

```python
from pulsegrid_sdk.models.impact_severity_breakdown import ImpactSeverityBreakdown

# TODO update the JSON string below
json = "{}"
# create an instance of ImpactSeverityBreakdown from a JSON string
impact_severity_breakdown_instance = ImpactSeverityBreakdown.from_json(json)
# print the JSON string representation of the object
print(ImpactSeverityBreakdown.to_json())

# convert the object into a dict
impact_severity_breakdown_dict = impact_severity_breakdown_instance.to_dict()
# create an instance of ImpactSeverityBreakdown from a dict
impact_severity_breakdown_from_dict = ImpactSeverityBreakdown.from_dict(impact_severity_breakdown_dict)
```
[[Back to Model list]](../README.md#documentation-for-models) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to README]](../README.md)


