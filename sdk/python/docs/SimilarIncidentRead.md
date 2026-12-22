# SimilarIncidentRead

One ranked \"similar incident\" hit with its match metadata.

## Properties

Name | Type | Description | Notes
------------ | ------------- | ------------- | -------------
**incident** | [**IncidentRead**](IncidentRead.md) |  | 
**same_fingerprint** | **bool** |  | 
**similarity** | **float** |  | 

## Example

```python
from pulsegrid_sdk.models.similar_incident_read import SimilarIncidentRead

# TODO update the JSON string below
json = "{}"
# create an instance of SimilarIncidentRead from a JSON string
similar_incident_read_instance = SimilarIncidentRead.from_json(json)
# print the JSON string representation of the object
print(SimilarIncidentRead.to_json())

# convert the object into a dict
similar_incident_read_dict = similar_incident_read_instance.to_dict()
# create an instance of SimilarIncidentRead from a dict
similar_incident_read_from_dict = SimilarIncidentRead.from_dict(similar_incident_read_dict)
```
[[Back to Model list]](../README.md#documentation-for-models) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to README]](../README.md)


