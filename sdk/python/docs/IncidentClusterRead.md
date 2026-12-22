# IncidentClusterRead

One recurring-incident pattern (a fingerprint group).

## Properties

Name | Type | Description | Notes
------------ | ------------- | ------------- | -------------
**fingerprint** | **str** |  | 
**first_seen** | **datetime** |  | 
**id** | **int** |  | 
**last_seen** | **datetime** |  | 
**occurrence_count** | **int** |  | 
**org_id** | **int** |  | 
**title** | **str** |  | 

## Example

```python
from pulsegrid_sdk.models.incident_cluster_read import IncidentClusterRead

# TODO update the JSON string below
json = "{}"
# create an instance of IncidentClusterRead from a JSON string
incident_cluster_read_instance = IncidentClusterRead.from_json(json)
# print the JSON string representation of the object
print(IncidentClusterRead.to_json())

# convert the object into a dict
incident_cluster_read_dict = incident_cluster_read_instance.to_dict()
# create an instance of IncidentClusterRead from a dict
incident_cluster_read_from_dict = IncidentClusterRead.from_dict(incident_cluster_read_dict)
```
[[Back to Model list]](../README.md#documentation-for-models) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to README]](../README.md)


